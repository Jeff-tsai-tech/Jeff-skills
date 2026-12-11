# Nano Banana 3 分层模具生成指南与提示词模板

> **核心原则**：直接将用户原生高清原图（经 `compositeOnWhite()` 无损叠纯白底，严禁超分或改色）送入 `gemini-nano-banana-3` 一次生成所有 4K 全身隔离模具与 2K 局部特写，从源头杜绝低清中转造成的 2–5px 位移和反复修补。

---

## 一、生成前必做：角色部件防漏清查表

在写生图任务列表前，先用读图工具仔细查看原图（尤其面部放大、双手放大、鞋袜放大），逐项核对以下易漏部位：

| 检查项 | 为什么容易漏 | 处理方式 |
|---|---|---|
| **露出的人耳 (`human_ear_L` / `human_ear_R`)** | 脸底提示词通常会移除人耳，若角色同时有兽耳极易忘记给人耳单独建层 | 若原图颊侧/发间露出人耳，**必须**单拆 `human_ear_L/R`（直接从原图提取可见耳廓 + 向鬓发遮挡侧延展 25px 耳根），置于兽耳之上、鬓发之下 |
| **交叉双腿前后 Z 序** | 交叉站姿或坐姿若默认左右同序会导致膝盖/小腿穿模 | 必须放大审视双腿交叉缝隙，确认真实前腿与后腿 `zIndex`，并为后腿被遮挡小腿内侧向掩盖侧外延 ~20px 补色 |
| **兽耳 / 头饰 / 呆毛** | 金链/发饰横穿兽耳与刘海 | 兽耳去链补绒 + 头饰独立蓝幕层 |
| **衣袖与裸臂分离** | 半透明袖、灯笼袖、宽袖会遮住整条手臂；且 `sleeves_only` 与 `shawl_ribbons` 易相互重绘 | 拆为「纯裸双臂白底层（按肘拆大臂/小臂，**并在手腕内收裁净手掌，避免与 2K 手指重影**）」+「纯空心衣袖蓝幕层」+「独立臂环/腕箍」+「纯飘带」，切分前必审图避开重绘区 |
| **双手逐指与掌心补全** | 张开手势或叉腰手势若整块导出无法做手指动画；白底过宽容差易吞掉掌缘高光 | 针对每只手从**原生原图**裁出 `1:1` 区域生成 2K 白底特写（抠图用较严容差 **`tol=11~12`** 保住掌缘高光）；有手指交叠遮挡的手掌补跑「去指补全掌心」 |
| **素体安全提示词与髋部轮廓** | 裸露描述易触发生图安全拦截返回空图；切除素体上臂残根时易斜切过深伤及胯部 | 躯干素体提示词写为「**穿着素雅贴身肤米色抹胸连体打底（mannequin bodysuit/leotard）的角色内胆素体**」；裁肩臂残根前先量测原图/模具左右髋宽 `x_min/x_max` |
| **高跟鞋/靴子与赤足分离** | 脚踝链、鞋带叠在脚背与鞋内衬上 | 拆为「脱鞋赤足双腿白底层（按膝拆大腿/小腿）」+「空心鞋履与脚链蓝幕层（后续分离鞋与脚链并补全鞋内衬）」 |
| **半透明薄纱 / 飘带 / 白绒** | 白底无法保留真实半透明 Alpha 且易吞白绒 | **强制使用纯蓝幕 `#0044FF`**，并启用 `remove_blue_bg(..., sheer=True)`；腕箍等不透明金饰若含半透明荷叶边需收紧切框并用羽化软裁袖层避免 L 形硬缺口 |
| **独立颈部与动态颈影** | 低头/转头时下颌下方容易露缝 | 躯干层中脖颈向上延展 +40px 以上，程序生成裁剪于 `neck_base` 的 `neck_shadow` |
| **表情切换层** | 2D 绑定需支持眨眼、AIUEO 张口、特殊眼效 | 面部 `1:1` 2K 蓝幕三件套：`neutral`（自然五官）、`expr_happy`（微笑闭眼+张口A）、`expr_special`（星芒眼/高光+O/U嘟嘴） |

---

## 二、双底色隔离策略（严禁混用）

| 目标层材质 | 必须底色 | 抠图参数 |
|---|---|---|
| 肤色躯干/双腿/赤足、纯裸双臂、纯净无耳脸底、后发/刘海/鬓发 | **纯白底 `#FFFFFF`** | `remove_white_bg(rgb, tol=18.0)` |
| 2K 双手逐指与掌心特写（含高光白边缘） | **纯白底 `#FFFFFF`** | `remove_white_bg(rgb, tol=11.0~12.0)` |
| 半透明薄纱袖、披帛飘带、发带、胯侧纱片、荷叶边大裙摆、胸下荷叶边 | **纯蓝幕 `#0044FF`** | `remove_blue_bg(rgb, sheer=True)` |
| 抹胸/前裙片/高跟鞋、立领/白绒兽耳、金属/宝石饰品、耳坠、五官与表情特写 | **纯蓝幕 `#0044FF`** | `remove_blue_bg(rgb, sheer=False)` |

---

## 三、标准提示词公共约束块

```js
const STRICT_LOCK = `CRITICAL PIXEL-LOCKED CHARACTER LAYER ISOLATION RULES:
- Output MUST maintain the EXACT same aspect ratio, framing, scale, pose, and 1:1 pixel coordinates as the reference image so this layer overlays pixel-perfectly on top of/underneath all other layers without shifting.
- Keep the EXACT same art style, lineart weight, lighting, and palette — do NOT boost saturation, warm the tone, or alter any detail.
- COMPLETELY INPAINT AND RECONSTRUCT all parts of the target layer occluded behind other layers with natural continuous anatomy, fabric folds, hair strands, and shading — NO cutout holes, NO missing gaps.
- Draw NOTHING outside the explicitly requested target layer.`;

const BG_WHITE = `BACKGROUND: 100% solid, flat, uniform pure white (#FFFFFF) with ZERO gradients, ZERO cast shadows, ZERO reflections, ZERO checkerboard patterns.`;

const BG_BLUE = `BACKGROUND: 100% solid, flat, uniform pure chroma-key blue (#0044FF) with ZERO gradients, ZERO shadows, ZERO reflections, ZERO checkerboard patterns. Where sheer fabric or white fur overlaps the blue screen, render clean natural semi-transparency or crisp edges against #0044FF.`;
```

---

## 四、推荐标准 4K 全身模具清单（并发 4 路一次跑完）

根据角色实际服饰删减或增补，一般 14–18 张 4K 图即可经几何切分扩展出 60–90 个独立商业散件：

1. `layer_01_back_hair`（白底）：仅完整波浪/长后发，移除头颈肩臂躯干并补全被遮挡中后发（后续拆中/左/右 3 束）
2. `layer_02_hair_ribbons_back`（蓝幕）：脑后发带/蝴蝶结（后续按上下/左右拆束）
3. `layer_03_skirt_back`（蓝幕）：后层裙摆/披风，移除双腿与前裙并补全整片内衬
4. `layer_04_body_bare_legs`（白底）：穿着素雅贴身肤米色抹胸连体打底（modest strapless skin-beige mannequin bodysuit/leotard）的角色内胆躯干 + 向上延展 +45px 脖颈 + 完整裸腿与赤足（严禁直写裸露词以防安全拦截；后续拆脖颈/躯干/左右大腿/左右小腿）
5. `layer_05_bodice_top`（蓝幕）：上衣/抹胸本体与胸下荷叶边（后续拆主体与荷叶边）
6. `layer_06_skirt_front`（蓝幕）：前裙片/围裙/长摆，移除上方腰链与遮挡手部并补全褶皱
7. `layer_07_skirt_side_sheer`（蓝幕）：左右胯侧半透明纱片/侧摆（按中线拆左右）
8. `layer_08_collar_waist_jewels`（蓝幕）：立领/项圈 + 腹部/腰部饰品链（移除手部遮挡并补全）
9. `layer_09_shawl_ribbons`（蓝幕）：左右飘带/披帛，补全肩袖衔接段（按中线拆左右）
10. `layer_10_beast_ears`（蓝幕，如有）：左右兽耳/发箍，去除横穿额链并补全耳根白绒
11. `layer_11_head_jewelry`（蓝幕）：额链/发饰 + 左右耳坠（后续拆额饰、宝石与耳坠）
12. `layer_12_face_base`（白底）：无五官、无刘海、无阴影、无耳的平滑纯净脸底
13. `layer_13_hair_bangs`（白底）：前刘海与冠发，移除额饰并补全发丝（后续拆中/左/右 3 束）
14. `layer_14_hair_sides`（白底）：左右贴脸长鬓发，向上延展发根（按中线拆左右）
15. `layer_15_bare_arms`（白底）：彻底脱掉衣袖与饰品的纯裸双臂与双手（后续按肘拆大臂/小臂）
16. `layer_16_sleeves_only`（蓝幕）：纯空心衣袖与袖箍（不含任何皮肤手臂）
17. `layer_17_arm_accessories`（蓝幕，如有）：臂环/袖带等独立上臂饰品
18. `layer_18_shoes_anklets`（蓝幕）：空心鞋履（补全内衬）与脚链/袜饰（后续按色度+高度分离鞋与脚链）

---

## 五、推荐 2K `1:1` 局部特写清单（从原生原图精准裁出）

直接从原生原图裁出 `1:1` 正方形区域送入 NB3（`aspectRatio: '1:1'`, `imageSize: '2K'`）：

1. **`face_closeup_neutral`**（蓝幕）：仅保留自然睁眼（含睫毛/眼线/双眼皮）、双眉（补全被刘海遮挡眉尾）、鼻尖、闭合微笑唇。后续由 `split_anime_eye` 自动拆为 7 层果冻眼（眼白 Stencil、虹膜补高光底、主/次高光、上/下睫毛、双眼皮）。
2. **`face_closeup_expr_happy`**（蓝幕）：相同像素坐标下仅输出温柔微笑闭眼弧线 + 张口 A 口腔（含上牙、粉舌、口腔内壁与外唇线），由 `split_open_mouth` 自动拆为 4 层 AIUEO 口腔。
3. **`face_closeup_expr_special`**（蓝幕）：相同像素坐标下输出金色星芒眼特效层 + O/U 嘟嘴口型。
4. **`hand_R_closeup_hd` / `hand_L_closeup_hd`**（白底）：移除袖箍、裙面与饰品，仅保留纯裸手掌、清晰分离的逐根手指与延展手腕。
5. **`hand_R_palm_thumb`**（白底，仅对有手指遮挡掌心的手势）：移除四指，补全掌心与拇指根部，避免手指屈伸时掌心露洞。
