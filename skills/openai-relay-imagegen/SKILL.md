---
name: openai-relay-imagegen
description: 在生成或编辑图片但会话缺少内置生图工具时，读取本 Skill 目录下 .env 中的第三方供应商地址和 API Key，调用 OpenAI 官方 Images API 完成生图。
---

# 通过第三方供应商调用 OpenAI 生图

第三方供应商提供的是 OpenAI 官方 API，按 OpenAI Images API 的接口和参数调用。

1. 读取本 Skill 目录下的 `.env`：`OPENAI_BASE_URL` 作为服务地址（包含 `/v1`），`OPENAI_API_KEY` 作为 API Key；直接发送 HTTP 请求时，使用 `Authorization: Bearer <key>`。以 `.env` 中的值为准，不使用环境中已有的同名变量。
2. 用户指定模型时使用该模型；否则默认使用 OpenAI 当前最新、效果最好的生图模型：
   - 先联网查询 OpenAI 官方模型文档 <https://developers.openai.com/api/docs/models>，确定官方最新且能力最强的生图模型；同代有多个变体时，选择官方描述为能力最强的一个，不选轻量或侧重速度的版本。
   - 再请求 `<OPENAI_BASE_URL>/models`，确认供应商提供该模型。
   - 无法联网查询时，在供应商模型列表的 `gpt-image-` 系列中选择版本号最高的旗舰模型；供应商不提供官方最新模型或模型列表不可用时，使用可用的最新生图模型。两种情况都在结果中说明实际使用的模型和原因。
3. 生成图片请求 `<OPENAI_BASE_URL>/images/generations`，编辑图片请求 `<OPENAI_BASE_URL>/images/edits`；解码返回的 `b64_json`，保存并展示生成的图片。

在请求进程内读取和使用 API Key，避免将其或 `.env` 内容输出到对话、日志或命令行参数。`.env` 缺失或缺少必填项时，提示用户参照同目录的 `.env.example` 创建；请求失败时，报告具体原因。
