# Skills 仓库协作说明

## 适用范围

本文件适用于仓库根目录及其所有子目录。

## 仓库目标

- 维护可在 Codex 与 Claude Code 中通用的 Agent Skills。
- 将 `skills/` 作为 skill 源目录，通过 `scripts/` 中的同步脚本发布到各工具的个人 skill 目录。
- 不提交本机状态、缓存、日志、临时文件、依赖目录或生成产物。

## Skill 目录约定

- 每个 skill 放在 `skills/<skill-name>/` 中，目录名使用小写字母、数字和连字符。
- 每个 skill 必须包含 `SKILL.md`，其 YAML frontmatter 至少包含 `name` 和 `description`。
- `name` 必须与目录名一致；`description` 必须同时说明 skill 的用途和触发场景。
- `SKILL.md` 保持简洁，正文使用明确的命令式说明；复杂资料放入 `references/`，可复用脚本放入 `scripts/`，输出资源放入 `assets/`。
- Codex 的界面元数据放在 `agents/openai.yaml`；使用官方 `skill-creator` 生成器创建或更新，不要手写不受支持的字段。
- 通用 `SKILL.md` 不依赖只在单一平台生效的 frontmatter 字段或参数占位符。调用示例同时给出 Codex 的 `$skill-name` 和 Claude Code 的 `/skill-name` 形式。

## 修改与校验

- 修改 skill 前，完整阅读适用的 `skill-creator` 规范和该 skill 的现有 `SKILL.md`。
- 修改完成后，运行 `skill-creator/scripts/quick_validate.py` 校验对应的 skill 目录。
- 更新 `agents/openai.yaml` 后，确认 `display_name`、`short_description` 和 `default_prompt` 与 `SKILL.md` 一致。
- 在 Windows 运行 `scripts/cmd/sync-skills.bat -WhatIf`，或在 macOS/Linux 运行 `scripts/bash/sync-skills.sh --what-if`，确认同步预演无错误。
- 检查 Codex 与 Claude Code 中的目标路径是否指向同一个源 skill，避免出现不同步的副本。

## Git 约定

- 提交前检查所有已跟踪改动和未跟踪文件，不要提交尚未检查的内容。
- 使用简洁的中文 Conventional Commit 信息，例如 `chore: 更新 Skill 同步规则`。
- 不添加 `Co-Authored-By` 等 trailer，不使用 GPG 签名弹窗。
- 遵守 `.gitignore`，不要强制提交被忽略的本机文件或生成内容。

## 进程清理

- 任务中启动的测试、构建预览或开发服务必须在任务结束前关闭。
- 结束任务前确认相关端口和子进程均已释放；仅当用户明确要求保留运行时例外。
