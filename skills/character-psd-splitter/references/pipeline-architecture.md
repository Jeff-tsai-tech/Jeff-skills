# 单遍无损拆图管线架构与工程避坑指南

> 本架构旨在实现**单遍一次出片**（无需针对单张立绘反复人工修补），所有核心算法已封装于 [../scripts/split_engine.py](../scripts/split_engine.py)。

---

## 一、为什么单遍即可达到商业级精度？

AI 生图模型（即便是 4K）每次独立生成隔离层时，必然存在 **1–5px 局部微偏移**、**轻度色温漂移**、**半透明薄纱 Alpha 不准** 与 **白底抠图暗边**。如果直接拼合 AI 层，就会产生肉眼可见的色差、双影和漏缝。

`split_engine.py` 用 4 步数学管线一次性消除这 4 类误差，把 AI 严格降格为「轮廓模具 + 隐藏遮挡区纹理提供者」，可见像素 **100% 锁定原生原图**：

```mermaid
flowchart LR
    A["原生原图 (Zero Upscale)"] --> B["1. 双底色抠图 + 紧致包围盒 PartStore"]
    B --> C["2. 分件级未遮挡 Sobel 边缘亚像素对齐"]
    C --> D["3. Step 5A: 前景抽样 CIELAB 仿射预对齐"]
    D --> E["4. Step 5B: 可见区 100% 原图直切 + 稀疏调和泊松补全 + Porter-Duff 反解"]
    E --> F["5. Step 5C: 纯背景外溢钳制 + 孤立细丝补归"]
    F --> G["6. 8-bit RLE PSD 导出校验 & 3D 检视网页"]
```

### 各阶段数学原语
1. **分件级局部 ROI 边缘对齐 (`PartStore.align_parts_local`)**
   - 对称部件（左右鞋、左右披帛、左右后发、左右鬓发、上下躯干与双腿）拆开后各自独立以**未被上层遮挡的前景 Sobel 梯度**与原图做 `phase_cross_correlation(..., upsample_factor=10)` 亚像素平移，消除整图共享平移导致的局部非刚性残差。
   - **关键限制**：切勿对**极小饰品**（如额心宝石、脚链、细耳环）、**高遮挡交叉件**（如被金链横穿的狐耳）或**弱边缘半透明薄纱袖**（`sleeve_L/R`，极易被内部强边误吸产生 3–5px 错位）单独重对齐；让它们沿用所属整层的对齐即可。
2. **Step 5A 前景抽样 CIELAB 预对齐**
   - 仅提取非透明像素（`crop[..., 3] > 2`）并按步长 `::4` 抽样拟合每个部件的 Lab 仿射参数（肤色组共享 `shift_only=True`），使被遮挡区的底色先接近原图色温；备用表情层继承对应默认层的校色参数。
3. **Step 5B 原图直切 + 稀疏调和泊松 + Porter-Duff 反解**
   - **不透明层**：未遮挡核心区 `vis_clean` 直接 100% 替换为原图像素；隐藏补全区 `unk = fg & ~vis_clean` 求解筛选拉普拉斯方程 $(\Delta - \lambda) d = 0$（边界 $d|_{\text{vis}} = I_{\text{orig}} - I_{\text{AI}}$），再加回 `I_AI + d`，保证掀开衣袖/裙片/刘海后过渡完全平滑无硬接缝。
   - **大网格性能铁律**：`solve_harmonic_offset` 将未知节点上限设为 `max_nodes=6000`（超限自动降采样网格求解后双线性插回），因为调和偏移场是低频 $C^\infty$ 光滑场，降采样误差 `< 0.05` 灰度级但 SuperLU 速度提升 20×。
   - **抗锯齿暗边反解 (`fringe_fix_parts`)**：白底抠出的头发/刘海/鬓发或蓝幕细链与**眼部 7 层细微边缘**（`eye_*_lashes_upper/lower`、`eye_*_crease`、`eye_*_iris`）叠在实色底（`B_a > 0.85`）上时，务必全部纳入 `fringe_fix_parts`，按 Porter-Duff 公式反解半透明边缘 RGB，彻底根除发丝与眼线暗边。
   - **半透明薄纱层 (`sheer_parts`)**：根据实际下层合成 `B_comp` 反解精确 `(target_rgb, target_a)`，并对薄纱下方隐藏区做泊松过渡，保留真实透肉/透裙质感。
4. **Step 5C 单遍防漏兜底与 Step 5D 透空薄纱深底保真**
   - **纯空气背景外溢钳制**：仅在原图绝对透明背景区（`orig_alpha_clean < 18`）将所有默认可见层的外溢 Alpha 钳制至不超过原图 Alpha，100% 保护内部隐藏补全区。
   - **孤立原图细丝补归 (`owner_candidates`)**：若原图存在 `orig_alpha > 35` 但拼合后 `comp_alpha < 25` 的漏切孤立发梢/飘带尖端，自动归位至空间最近的候选前景部件。**禁止把大拇指/独立手指放入 `owner_candidates`**，避免吸收袖口或腕部杂点撑大包围盒。
   - **鬼影底色清理与透空薄纱指数 Alpha 归一化（Step 5D）**：AI 补全的 `hair_back_*` 常在原图透空薄纱背后多画不透明发块（白底看不出、深色棋盘格下显雾）。`ghost_underlay_ids` 会在 `(orig_alpha_clean < 230) & (sheer_a > 0.08)` 处平滑衰减鬼影发块；随后对纯透空薄纱像素按 $1 - (1 - a_k)^p = a_{\text{orig}}$ 同步校准叠加 Alpha 与顶层 RGB，确保深色棋盘格下通透度与原图一致。
5. **7 层果冻眼与 4 层口腔通用拆分 (`split_anime_eye` / `split_open_mouth`)**
   - 已内置于 `split_engine.py`：眼部分离严格区分**珊瑚红眼影**（$G > B - 4$ 且低 $(G-B)/(R-B)$）与**上虹膜紫暗阴影**（$B > G$），避免虹膜上方被眼影误切出缺口；眼白 Stencil 仅用纯净高亮白区（`lum > 195, sat < 35`）做内插填充，双睫毛/双眼皮内置连通域 + 垂直脊线双兜底。

---

## 二、高分辨率（3K–4K+）性能与防坑清单

| 坑点 | 症状 | 强制规范（已内置于脚本） |
|---|---|---|
| **低清图放大做基准** | 线条发虚、局部形变 3–5px 引发多轮修补 | 必须直接用用户原生高清原图，严禁 AI 超分 |
| **全画布 float32 常驻内存** | 80+ 层 `3072×5456×4` float32 占 >12 GB RAM 换页卡死 | 每生成一层立即 `PartStore.store_full()` 裁为紧致 bbox 并 `del` 全图；用 `np.ogrid` 替代 `np.mgrid` |
| **全画布大核 `gaussian_filter`** | 每次 `poly_mask` 耗时 2–3s，总计拖慢 70s+ | `poly_mask` 在 `h >= 2000` 且 `feather >= 2` 时自动 1/4 缩放羽化再双线性放大 |
| **原图底边/画框边缘杂点** | 误触发整图外轮廓判断与审计异常 | `load_native_original()` 自动在引导掩码中屏蔽底边 1–2px 杂边与外框 40px 内孤立小杂点，原图磁盘文件保持原样 |
| **白底 QA 掩盖半透明偏实** | 白底 MAE < 1.0 但深色棋盘格下薄纱发白偏实 | `run_pixel_audit_and_qa()` 同步输出 `#1e2330` 深色底审计指标与第 5 张诊断图 `diag_dark_compare.png` |
| **Windows Node ESM 绝对路径** | `import 'd:/...'` 报 `ERR_UNSUPPORTED_ESM_URL_SCHEME` | 在 scratch 脚本导入 `nb3_client.mjs` 时使用 `file:///d:/...` URL 协议 |
| **PSD 预览图黑边/发灰** | Photoshop 缩略图或 `psd_tools` 预览变脏 | 遵循 Adobe PSD 规范：合并 `ImageData` RGB 必须先预合成在纯白底上 |
| **检视页画布被 flex 压扁** | 2D 卷帘或 3D 场景只显示半截或错位 | `.canvas-2d` 与 `.scene3d-root` 必须保留 `flex-shrink: 0` |
| **半透明卷帘双重叠加** | 卷帘中线两侧颜色深浅不一 | 原图用 `clip-path: inset(0 ${100-pct}% 0 0)`，散件层用互补 `inset(0 0 0 ${pct}%)` |
| **局域网设备打不开检视页** | 只绑定了 `127.0.0.1` | 必须使用 `python -m http.server <port> --bind 0.0.0.0 --directory <out_dir>` |
