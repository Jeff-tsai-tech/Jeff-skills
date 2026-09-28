---
name: codex-config-imagegen
description: 在生成图片但会话缺少内置生图工具时，复用本地 Codex 配置中的 base_url 和 experimental_bearer_token，通过 OpenAI 中转 API 完成生图。
---

# 复用 Codex 配置生图

缺少内置生图工具时，使用本地配置中的连接信息继续完成生图。

1. 解析 `~/.codex/config.toml`，根据生效的 `model_provider`（包括启用的 profile）找到对应的 `model_providers` 配置。
2. 读取该提供商的 `base_url` 和 `experimental_bearer_token`，分别作为 OpenAI 兼容客户端的服务地址和 API Key；直接发送 HTTP 请求时，使用 `Authorization: Bearer <token>`。
3. 通过该连接调用生图 API，保存并展示生成的图片。

在请求进程内读取和使用令牌，避免将其输出到对话、日志或命令行参数。配置缺失或请求失败时，报告具体原因。
