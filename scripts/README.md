# 同步脚本

`scripts/` 按运行平台分目录：

- `cmd/`：不依赖 PowerShell 的 Windows Batch 同步实现。
- `bash/`：macOS 与 Linux 共用的 Bash 同步实现。

两个实现都会根据脚本所在位置定位项目根目录：扫描项目 `skills/` 下包含 `SKILL.md` 的非隐藏目录，在 `~/.codex/skills` 与 `~/.claude/skills` 中创建指向它们的目录链接（不依赖 `~/.agents/skills`），并在 `~/.gemini/config/skills.json` 维护指向项目 `skills/` 目录的 Antigravity 全局发现清单（避免 Windows 下 Antigravity 忽略目录 Junction）。遇到同名的普通目录、文件、指向其他目标的链接或内容不一致的 `skills.json` 时，脚本会保留原路径并返回错误。启用清理选项后，脚本会删除 Codex 与 Claude Code 中源目录已不存在的非隐藏 skill 链接。如果 Codex 或 Claude Code 的目标根目录本身就是指向源目录的链接或 Junction，脚本会将该平台视为已同步并报告 `keep`，不再为其逐个创建或清理入口。

## macOS 与 Linux

```bash
./scripts/bash/sync-skills.sh --what-if
./scripts/bash/sync-skills.sh
./scripts/bash/sync-skills.sh --prune
```

可用选项：

- `--source-skills PATH`：覆盖默认的项目 `skills/` 源目录。
- `--codex-skills PATH`：指定 Codex 目标目录。
- `--claude-skills PATH`：指定 Claude Code 目标目录。
- `--antigravity-manifest PATH`：指定 Antigravity `skills.json` 清单路径。
- `--prune`：删除失效的 skill 符号链接。
- `--what-if`：只显示计划执行的创建与删除操作。

## Windows

在命令提示符或 PowerShell 中运行：

```bat
scripts\cmd\sync-skills.bat -WhatIf
scripts\cmd\sync-skills.bat -Prune
```

默认源目录同样是项目 `skills/`；可用 `-SourceSkills PATH`、`-CodexSkills PATH`、`-ClaudeSkills PATH` 和 `-AntigravityManifest PATH` 覆盖源目录与各平台目标路径。脚本只使用 Windows 自带的 `cmd.exe` 命令创建和维护 Junction 及清单文件，不再调用 PowerShell。

也可以在资源管理器中双击运行；建议先使用 `-WhatIf` 预览将要创建的 Junction。
