---
name: character-psd-splitter
description: >-
  Single-pass commercial character illustration splitting pipeline: takes a single
  native high-resolution character RGBA illustration and produces 60–90+ isolated transparent
  PNG parts (with occlusion inpainting, individual fingers, 7-layer eyes, AIUEO mouth,
  sheer fabric preservation, and human/beast ear separation), an Adobe-compliant 8-bit RGB RLE
  multi-group PSD verified lossless via psd_tools, and an interactive 3D exploded-layer +
  complementary-curtain HTML viewer served on LAN. Use when the user wants to split/decompose
  a character illustration into rig-ready parts (for 2D rigging, Spine, Live2D, VTuber, etc.),
  export a commercial layered PSD, or build a 3D layer inspection webpage without modifying main
  project code.
---

# 角色立绘单遍商业拆图、PSD 导出与 3D 检视管线

将单张原生高清角色立绘（RGBA PNG）通过**单遍通用管线**转化为商业级可绑定散件套件、无损多层分组 PSD 与交互式 3D 分层检视网页。

## 核心铁律（执行前必读）

1. **原生原图唯一基准**：严禁对输入原图做 AI 超分放大、严禁修改原图色调/明度/线条/五官细节。所有直接可见像素 **100% 从原图直切**，AI 仅作轮廓模具与被遮挡隐藏区的纹理提供者。
2. **单遍一次出片，不陷入反复手工修补**：直接基于原生原图生成 4K/2K 模具，并走完 [scripts/split_engine.py](./scripts/split_engine.py) 的标准化单遍管线（分件对齐 → 原图直切+泊松补全 → Porter-Duff 反解 → 纯背景钳制与细丝补归）。仅当一次过 QA 审图发现**结构性漏件**（如漏掉人耳或大块部件缺失）时才针对性补件，不做无止境微调。
3. **目录隔离与安全**：产物输出到独立目录（如 `<character>-parts/`），不修改主项目无关代码；从 `.env` 动态读取 `GOOGLEAPIKEY`（严禁硬编码或打印）。

## 依赖环境

- **Node.js (v20+)**: `pngjs`
- **Python (3.11+)**: `PIL (Pillow)`, `numpy`, `scipy`, `scikit-image`, `psd-tools`
- **API**: 工作区 `.env` 中配置 `GOOGLEAPIKEY`（调用 Google 官方 `gemini-nano-banana-3`）

---

## 6 阶段单遍标准流程

### 阶段 1：原图审视与防漏部件清查
1. 检查输入原图尺寸与 Alpha 通道（确认原生宽高 `W×H`），用读图工具审视原图全身、面部放大、双手放大与鞋袜/交叉腿放大。
2. 对照 [references/nb3-prompt-cookbook.md](./references/nb3-prompt-cookbook.md) 中的**角色部件防漏清查表**列出该角色所有真实部件（**务必核查是否露出人耳 `human_ear_L/R`、交叉双腿前后 Z 序**、兽耳/头饰、衣袖与裸臂在腕部裁净分离、鞋履与赤足分离、双手逐指、半透明薄纱与飘带、表情切换层），确定自底向上的 `zIndex` 顺序与分组。

### 阶段 2：双底色 AI 模具生成（Nano Banana 3）
1. 使用 [scripts/nb3_client.mjs](./scripts/nb3_client.mjs) 的 `compositeOnWhite(srcPng, refWhitePng)` 将原生原图无损叠纯白底（保持原图尺寸与构图），并按需从原生原图直接裁出面部与双手 `1:1` 特写参考图。
2. 按 [references/nb3-prompt-cookbook.md](./references/nb3-prompt-cookbook.md) 的双底色规则编写批量任务脚本并调用 `runBatchNB3(jobs, { concurrency: 4 })`：
   - **纯白底 `#FFFFFF`**：肤色躯干/四肢/赤足、纯裸双臂、纯净无耳脸底、后发/刘海/鬓发、双手特写。
   - **纯蓝幕 `#0044FF`**：半透明薄纱/飘带/荷叶边、白绒/立领、金属宝石饰品、鞋履、面部自然与表情特写。

### 阶段 3：单遍无损拆图与一次过像素 QA
1. 编写角色级轻薄装配脚本（放入 scratch 目录），直接导入 [scripts/split_engine.py](./scripts/split_engine.py) 按顺序执行：
   - `load_native_original()` 加载原生原图与去杂边/去外框孤立杂点引导掩码；
   - `remove_white_bg()` / `remove_blue_bg(sheer=...)` + `align_layer_to_orig_edges()` 加载 4K 模具（双手高光白底特写使用 `tol=11.0~12.0`）；
   - 按关节/左右切分（`poly_mask` 自动 1/4 加速羽化）并立即通过 `PartStore.store_full()` / `store_from_box()` 裁紧入库；小臂于手腕内侧平滑裁净；先量测躯干左右髋宽再切肩臂残根；直接调用内置 `split_anime_eye()` 与 `split_open_mouth()` 拆分 7 层果冻眼与 4 层口腔；对露出的人耳从原生原图直切并向鬓发遮挡侧延展耳根；
   - 调用 `store.align_parts_local(...)` 对对称/长条部件做分件级未遮挡 Sobel 边缘亚像素对齐（**跳过极小饰品、强交叉件与弱边缘半透明袖**，详见 [references/pipeline-architecture.md](./references/pipeline-architecture.md)）；
   - 调用 `reconstruct_from_original(..., ghost_underlay_ids=...)` 一次性完成 **Step 5A（CIELAB 预对齐）→ Step 5B（原图直切 + 稀疏泊松残差补全 + Porter-Duff 反解）→ Step 5C（纯背景外溢钳制 + 孤立发丝补归）→ Step 5D（透空薄纱鬼影底色清理与指数 Alpha/RGB 归一化）**；
   - 调用 `emit_parts_and_rig(...)` 输出紧致 RGBA PNG 与 `rig.json`；
   - 调用 `run_pixel_audit_and_qa(..., dark_rois=...)` 输出全图/分区白底与深色底（`#1e2330`）RGB MAE、半透明 Alpha 偏差及 **5 张 QA 诊断图**。
2. **必须用读图工具审阅 5 张 QA 图**（`diag_face_diff.png`、`diag_full_audit_diff.png`、`diag_dark_compare.png`、`sanity_split.png`、`sanity_stripped.png`）：确认无漏件/无误切缺口、全图不透明区 RGB MAE `< 1.5`、深色底下薄纱通透度与原图一致、掀开衣袖/裙片/鞋履/刘海后隐藏补全区过渡平滑。

### 阶段 4：导出并无损校验商业级 PSD
运行通用 CLI [scripts/export_psd.py](./scripts/export_psd.py)（支持可选 `--tree <psd_tree.json>` 自定义中英文多层分组，不传则按 `rig.json` 的 `group` 与 `zIndex` 自动分组）：

```bash
python <skill_dir>/scripts/export_psd.py \
  --dir <out_dir> \
  --out <character>-parts-HD.psd
```

脚本会自动通过 `psd_tools.PSDImage.open()` 完成以下硬性断言并回写 `rig.json`：
- 画布尺寸与原图完全一致、8-bit RGB、RLE 压缩、300 DPI、Adobe 白底预合成 `ImageData`；
- 图层组数、像素层数、默认可见性（备用表情层与底部原图对照层隐藏）严格匹配；
- 逐层像素无损往返误差 `max_layer_err == 0`；
- `psd.composite()` 与 Python 拼合图 RGB MAE `< 1.0`。

### 阶段 5：生成交互式 3D 分层检视网页
运行通用 CLI [scripts/build_viewer.py](./scripts/build_viewer.py)：

```bash
python <skill_dir>/scripts/build_viewer.py \
  --dir <out_dir> \
  --title "<角色名>"
```

生成的 `<out_dir>/index.html` 自动保障：
- 画布动态适配原图分辨率，`.canvas-2d` 与 `.scene3d-root` 严格保留 `flex-shrink: 0`；
- 2D 卷帘对比使用左右互补 `clip-path`，防止半透明层双重叠加；
- **3D 立体分层默认关闭文字标签**（`labelMode = 'off'`，用户点击切换或聚焦单层再显示）；
- 顶部提供一键下载 PSD 按钮，支持 3D 拆开/拼合动画、散图画廊、剥离遮挡预览与表情切换。

### 阶段 6：启动局域网共享服务与最终验收
1. 启动（或确认已有）绑定 **`0.0.0.0`** 的静态服务（**严禁只绑 `127.0.0.1`**；若默认端口 `8765` 被占用则递增端口如 `8766`）：
   ```bash
   python -m http.server 8765 --bind 0.0.0.0 --directory <out_dir>
   ```
2. 验证 `http://<LAN_IP>:<port>/`、`rig.json`、PSD 下载链接（`HEAD` 检查 `HTTP 200` 与 `Content-Length`）及关键散件 PNG 均返回 `HTTP 200`（若中途重出过散图，提醒用户在浏览器 `Ctrl + F5` 强刷清缓存）。
3. 核查 `git status`，确认未误改无关主项目文件，向用户交付文件清单、量化 QA 指标与局域网访问地址。

---

## 硬性质量门禁

| 门禁项 | 验收标准 |
|---|---|
| **原图保真** | 原生分辨率直切，无 AI 超分，全图不透明区 RGB MAE `< 1.5`，深色底半透明区与原图 Alpha 一致 |
| **防漏与补全** | 读图核验 5 张 QA 图（含深底对比），人耳/发尖/鞋衬/领口/半透明薄纱/髋腰轮廓无漏件与误切，剥离图隐藏区无硬接缝 |
| **PSD 商业可用** | `psd_tools` 独立校验 `max_layer_err == 0`、`composite() MAE < 1.0`、8-bit RGB RLE、中英文清晰分组 |
| **检视页规范** | `.canvas-2d`/`.scene3d-root` 含 `flex-shrink: 0`、卷帘互补 `clip-path`、3D 标签默认关闭、PSD 一键下载 |
| **局域网可达** | 绑定 `0.0.0.0:<port>`，页面与 PSD 下载实测 `HTTP 200` |
