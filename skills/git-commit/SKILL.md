---
name: git-commit
description: Use when the user asks to create a git commit, commit current changes, or generate and run a concise Chinese Conventional Commit message. Accept optional context after the skill invocation, such as an issue ID, and prefix the commit description with it.
---

# 中文 Git 提交

用中文生成并执行 Git 提交。

## 读取可选附加信息

- 将 skill 调用后面的内容作为一个可选的“附加信息”参数。例如，Codex 调用 `$git-commit bug22` 或 Claude Code 调用 `/git-commit bug22` 时，附加信息都是 `bug22`。
- 用户用“附加信息为 bug22”“带上 bug22”等方式明确指定时，也将 `bug22` 作为附加信息。
- 只去除附加信息首尾的空白；不要改写、翻译或遗漏用户提供的内容。
- 未提供附加信息时，不要自行补充。

## 提交流程

1. 并行运行 `git status --short`、`git diff HEAD` 和 `git ls-files --others --exclude-standard`，检查已跟踪改动和未跟踪文件。
2. 读取每个未跟踪文件的内容后再生成提交摘要；对于二进制、大型或生成文件，至少确认文件类型、用途和规模。不要提交尚未检查的文件。
3. 分析改动并生成一条 Conventional Commit 提交信息：
   - 总长度以 100 个字符为参考，不强制；信息确实无法压缩时可适当超出，但不要超过必要长度。
   - 类型只能是 `feat`、`fix`、`refactor`、`style`、`docs` 或 `chore`。
   - 无附加信息时使用 `类型: 描述`，冒号必须是半角字符，冒号后保留一个空格。
   - 有附加信息时使用 `类型: 附加信息-描述`，将附加信息放在描述最前面，并用半角短横线连接改动摘要。
   - 使用中文简洁明了地描述改动，删除空话和冗余词；尽量压缩到 100 字符以内，但以信息完整为先，不要为了凑长度而丢失关键信息；不要删改附加信息。附加信息本身过长时，在提交前询问用户。
   - 提交信息必须以类型开头；开头不能有 `@`、`#`、`*`、`-`、空格、引号或其他字符。
   - 直接使用纯文本，不要用反引号包裹，不要添加 `Co-Authored-By` 等 trailer。
4. 暂存已检查的所有改动并提交：

```text
git add -A
git commit --no-gpg-sign -m "<中文提交信息>"
```

5. 提交完成后，输出提交信息和 commit hash。

## 示例

在 Codex 中调用 `$git-commit bug22`，或在 Claude Code 中调用 `/git-commit bug22`，改动内容是修复登录失败问题时，生成：

```text
fix: bug22-修复登录失败问题
```
