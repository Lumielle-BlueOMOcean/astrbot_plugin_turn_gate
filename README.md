# 微光-对话轮数闸门（astrbot_plugin_turn_gate）

为 bot 之间的自动对话提供轮数限制与缓冲轮数，让对话丝滑收尾——你的 bot 不用忍受孤独，同时防止无限回环消耗 LLM 费用。

## 功能

- 仅对配置的受监控 UMO 会话生效，其余会话不受影响。
- 每个对话窗口限制最大回复轮数（LLM 调用次数）。
- 轮数用完后发送一条固定收尾提示，并拦截后续回复。
- 同一 UMO 内消息间隔超过设定值，视为新一轮对话，计数重置。

## 配置项

| 配置 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| enabled | bool | true | 总开关 |
| target_umos | list | [] | 受监控 UMO 列表，格式 {platform_name}:{message_type}:{session_id} |
| window_gap_minutes | int | 600 | 窗口间隔（分钟），超过则重置计数 |
| max_rounds | int | 15 | 每窗口最大回复轮数 |
| farewell_message | string | 见 schema | 达到上限时发送的收尾提示 |

## 安装

将插件目录放入 AstrBot `data/plugins/` 下，重载后在 WebUI 配置 `target_umos` 生效。

## 说明

- 计数按本 bot 的 LLM 回复次数计算。
- 达到上限后，第一条消息发送收尾提示并拦截，之后同窗口内静默拦截。
- 建议在两个互相聊天的 bot 实例上都部署本插件。
