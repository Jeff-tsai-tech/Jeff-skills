# Skills 仓库协作说明

## 适用范围

本文件适用于仓库根目录及其所有子目录。

项目领域术语以根目录的 `CONTEXT.md` 为准。

## 仓库目标

- 维护可在 Codex、Claude Code 与 Antigravity 中通用的 Agent Skills。
- 将 `skills/` 作为唯一的 Skill 源目录，通过 `scripts/` 中的同步脚本同时同步到 Codex、Claude Code 与 Antigravity 的个人 Skill 配置。
- 不提交本机状态、缓存、日志、临时文件、依赖目录或临时产物；明确属于 Skill、运行时必需且需要版本管理的 Skill 资产除外。

## 自有 Skill 目录约定

- 每个 skill 放在 `skills/<skill-name>/` 中，目录名使用小写字母、数字和连字符。
- 每个 skill 必须包含 `SKILL.md`，其 YAML frontmatter 至少包含 `name` 和 `description`。
- `name` 必须与目录名一致；`description` 必须同时说明 skill 的用途和触发场景。
- `SKILL.md` 保持简洁，正文使用明确的命令式说明；复杂资料放入 `references/`，可复用脚本放入 `scripts/`，输出资源放入 `assets/`。
- 需要创建或更新 Codex 界面元数据时，将其放在 `agents/openai.yaml`，并使用官方 `skill-creator` 生成器；`display_name`、`short_description` 和 `default_prompt` 必须与 `SKILL.md` 一致，不要手写不受支持的字段。
- 通用 `SKILL.md` 不依赖只在单一平台生效的 frontmatter 字段或参数占位符。
- 不强制添加调用示例；仅当正文确实需要展示调用方式时，才同时给出 Codex 的 `$skill-name` 和 Claude Code / Antigravity 的 `/skill-name` 形式。

## Skill 修改授权

- 未获得用户明确的创建或修改指令时，不得修改 `skills/` 下的任何内容；仅允许进行只读检查。
- 授权范围可以是一个 Skill，也可以是能从用户指令和仓库客观确定的 Skill 集合，不要求逐个点名；模糊的整理意图不构成授权。
- 只允许修改授权范围内的 Skill 本身，包括由本次变更直接引起的同一 Skill 目录内的必要关联文件；不得触碰其他 Skill 或目录外内容。
- 写入完成即结束，不自动运行校验、同步预演、真实同步、Git 操作或其他后续操作。
- 修改自有 Skill 前，完整阅读适用的 `skill-creator` 规范和该 Skill 的现有 `SKILL.md`。
- 用户明确要求下载或添加第三方 Skill 时，直接将上游内容原样写入 `skills/`，不检查、不校验、不适配其内容。

## 同步脚本契约

- 每个同步批次必须同时覆盖 Codex、Claude Code 与 Antigravity，不提供单平台同步模式；各平台的目标路径允许分别覆盖。
- 默认配置目标分别为 Codex 的 `~/.codex/skills`（目录链接 / Junction）、Claude Code 的 `~/.claude/skills`（目录链接 / Junction）与 Antigravity 的 `~/.gemini/config/skills.json`（全局发现清单，直接指向源 `skills/` 目录）；Windows 使用对应的 `%USERPROFILE%` 路径。
- 修改任何目标前，先完整预检全部受支持平台。任一计划位置存在冲突（包括 Antigravity 清单已存在且内容与预期不一致）时，整个同步批次必须零修改退出。
- 目标根目录不存在不属于冲突；仅在完整预检成功后创建缺失目录。
- 非当前仓库托管的入口如果占用待同步名称，视为预检冲突；与计划变更无关时保留并报告，不阻断同步。
- 同步脚本只负责建立和维护入口，不校验 Skill 内容。
- 清理必须由 `--prune` 或 `-Prune` 显式启用，普通同步不得删除任何入口。
- 只有链接或 Junction 保存的目标路径的直接父目录是本次配置的源 Skill 目录时，才能确认该入口由当前仓库托管；目标不存在时仍按保存的路径判断。无法确认所有权时必须保留并报告。
- 预检通过后的执行阶段如果意外失败，明确报告错误即可，不要求回滚本批次已经完成的修改。
- macOS/Linux 的 Bash 脚本和 Windows 的 Batch 脚本保持零额外运行依赖；不得引入 Python、Node.js 或 PowerShell。

## Git 约定

- 提交前检查所有已跟踪改动和未跟踪文件，不要提交尚未检查的内容。
- 使用简洁的中文 Conventional Commit 信息，例如 `chore: 更新 Skill 同步规则`。
- 不添加 `Co-Authored-By` 等 trailer，不使用 GPG 签名弹窗。
- 遵守 `.gitignore`，不要强制提交被忽略的本机文件或临时产物。

## 进程清理

- 任务中启动的测试、构建预览或开发服务必须在任务结束前关闭。
- 结束任务前确认相关端口和子进程均已释放；仅当用户明确要求保留运行时例外。
