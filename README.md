<img src="custom_components/last_motion/brand/icon.png" width="96" alt="Last Motion Sensor" />

# Last Motion Sensor（最后触感）

在 Home Assistant 中实时追踪并显示最后被触发的人体感应器（Motion / Occupancy / Presence），支持在“集成 - 已配置”界面中为每个现有人体感应器设置**简称**（如 `餐`、`TV`、`廊`）。主状态始终只显示最后触发传感器的**单个简称**，既适合顶部徽章展示，也能让 `history-graph` 历史趋势图卡在较窄的色条内直接显示名称文字。

## v2.1.0 主要优化与功能

- **单个简称主状态**：主状态仅输出最后触发感应器的单个简称（不再拼接多条名称），完美适配 `history-graph` 历史趋势图卡色条内嵌文字显示，并保持每个房间固定颜色。最近触发列表仍完整保留在 `recent_motions` 与 `recent_history` 属性中。
- **人体感应器简称配置（UI）**：通过 **设置 -> 设备与服务 -> 集成 - 已配置 -> Last Motion Sensor -> 配置**，自动扫描现有人体感应器，直接为每个传感器填写简称（建议 1~2 字；留空则恢复默认名称）。
- **状态防误触发**：事件监听器为纯同步 `@callback`，仅在传感器状态从非 `on` 跃迁为 `on` 时记录，避免 HA 启动初始化（`None -> on`）或属性刷新（`on -> on`）造成误触发。
- **重启状态恢复**：基于 `RestoreEntity` 持久化最近触发历史与时间戳，重启 Home Assistant 后不再重置为“尚未触发”，并兼容恢复旧版 v1.0.0 的 `source_entity`。
- **支持人体存在/占用传感器**：默认同时监听 `motion`、`occupancy`、`presence` 三类传感器，可在配置中按需关闭。
- **长度安全保护与资源清理**：主状态自动受 255 字符长度保护；使用 `async_on_remove` 管理监听生命周期，避免重载时内存泄漏。

## 安装方式

1. **Marketplace / HACS 安装**：在 Home Assistant Marketplace 或 HACS -> 自定义存储库（Custom Repositories）中填入 `https://github.com/buxiny/last_motion`，类型选择“集成”。
2. **手动安装**：将 `custom_components/last_motion` 目录复制到 Home Assistant 配置目录下的 `/custom_components/` 中，然后重启 Home Assistant。

## 配置步骤

### 方式一：UI 界面配置（推荐）

1. 打开 Home Assistant，进入 **设置 -> 设备与服务 -> 添加集成**。
2. 搜索并添加 **Last Motion Sensor**。
3. 按需选择是否包含人在/占用传感器。
4. 进入 **设置 -> 设备与服务 -> 集成 - 已配置**，找到 **Last Motion Sensor**，点击 **配置**。
5. 为扫描到的各个人体感应器填写简称（例如将 `客厅小米人体感应器` 简写为 `客`、`餐厅人在传感器` 简写为 `餐`），保存后立即生效。

### 方式二：兼容旧版 `configuration.yaml`

若之前已在 `configuration.yaml` 中配置过：

```yaml
sensor:
  - platform: last_motion  # 最后被触发的人体 Motion 传感器
```

升级后会自动触发导入为 UI 集成（单实例去重），并保留原有实体 `unique_id` 与设备标识。导入完成后即可在 **集成 - 已配置** 界面中管理简称。

## 实体属性说明

| 属性名 | 说明 |
| --- | --- |
| `last_triggered` | 最新触发时间的 ISO 8601 字符串 |
| `source_entity` | 最新触发传感器的 `entity_id`（兼容旧版） |
| `device_info` | 最新触发传感器的原始名称（兼容旧版） |
| `display_name` | 最新触发传感器的简称（未设置时为原始名称） |
| `recent_motions` | 最近触发传感器的简称列表（按新到旧去重排序） |
| `recent_history` | 包含 `entity_id`、`name`、`raw_name`、`triggered_at` 的详细历史列表 |
| `short_names_count` | 当前已配置简称的传感器数量 |
