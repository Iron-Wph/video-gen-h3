# 《余光》关键帧候选与提示词记录

> 生成方式：Codex 内建 `imagegen`，seed 不可用，记录为 `null`。
> 输入锁：`AGLO_CHAR-m7_v02_ref-body` 与 `AGLO_LOC-greenhouse_v01_plate-wide` 已批准。
> 状态：用户于 2026-08-23 回复“都批准”；六张当前关键帧已按 asset_id + SHA-256 绑定批准。
> H3 创建请求：0；ComfyUI queue：0；视频生成：0。

## 公共不可变字符串

```text
ID_M7: M-7，一台约 60 厘米高的老旧温室维护机器人，米白掉漆珐瑯圆顶头壳，单条水平青色传感器窄缝，左颞有三角凹痕，污黑黄铜四肢，右肩斜挎暗绿帆布工具包。
LOCK_GREENHOUSE: 城市高层屋顶上的老式圆顶温室，生锈细钢框、带蓝灰冷凝水的玻璃顶、断电的破损水培槽、滴水的透明软管与少量枯叶；地面只有一只潮湿素烧陶盆作为主体。
LIGHT_INVARIANT: 日出前蓝灰天光穿过破损玻璃顶，大面积、柔和、无直射阳光；全片任一时刻只有一处黄金暖光，暖光依次位于 M-7 胸口、土壤下和花心，不得在两个位置同时出现。
```

## SH01 · 选择

当前候选：

| role | file | SHA-256 |
|---|---|---|
| first | `assets/candidates/AGLO_SC01_SH01_v03_kf-first.png` | `ff7abe1203a92f8b6ef586a3672a6e6a32b3e39618441b95337412db68ac1eea` |
| last | `assets/candidates/AGLO_SC01_SH01_v03_kf-last.png` | `1c791b03f97b5db096edb700903ed37c0d894f6abb9103ecb925d2d01ea2b774` |

### 首帧最终有效提示词

```text
AGLO_SC01_SH01 kf-first. Wide shot, eye level, camera height 80 cm, 35mm equivalent, native 16:9. Use the approved M-7 reference for identity/materials and the approved greenhouse plate for geometry/palette. ID_M7 verbatim. M-7 kneels in the right third facing screen-left. Its empty hexagonal chest is open and black. The right hand, with exactly three digits, holds exactly one thumb-sized glowing hexagonal glass cell directly in front of the chest; the left three-finger hand rests beside the knee. The same chipped terracotta pot and closed bud remain lower-left. LOCK_GREENHOUSE verbatim. LIGHT_INVARIANT verbatim. The cell is the only warm source, lighting only the right hand and chest rim. Pot left, M-7 right, clear triangle chest-cell-bud. Preserve the canvas-right triangular dent, single cyan slit and right-shoulder bag. No text, extra figure, extra limb/finger, second pot/flower/cell, open flower, second warm light, sun, neon or watermark.
```

修订链：v01 生成构图；v02 只把两手改为恰好三指；v03 只把三角凹痕从画面左侧移到批准角色图的画面右侧。

### 尾帧最终有效提示词

```text
Derive from SH01 v03 first; do not regenerate the world. Keep M-7, pot, bud, greenhouse, camera, light and grain unchanged. Complete only the connected right-arm endpoint: one normal upper arm, one elbow, one normal forearm and one wrist; no telescoping segment or duplicate joint. The same three-finger hand carries the same cell toward screen-left/down and stops with the cell just above the cracked soil near the stem without touching it. The cell remains the only warm source; the chest stays black. Hold head, dent, left arm, kneeling pose, bag, pot chip, soil cracks and closed bud unchanged. No extra joint, finger, limb, cell, light, text or watermark.
```

修订链：v03a 完成电芯终点但右臂伸缩；当前 v03 last 只把右臂修回单上臂/单肘/单前臂结构。当前剩余 Amber 风险是首尾帧之间的右臂跨度较大，需在视频费用批准前再次提示。

## SH02 · 承担

当前候选：

| role | file | SHA-256 |
|---|---|---|
| first | `assets/candidates/AGLO_SC01_SH02_v01_kf-first.png` | `5dd6b157a2cd1c7eed18214ae2f423c410973b0e92eb63c2f020b12e55e432fc` |
| last | `assets/candidates/AGLO_SC01_SH02_v01_kf-last.png` | `59c1dab3ea2c00904f18601cac6bb27236f1a8f30af792539a4b8e3affce3368` |

### 首帧最终提示词

```text
AGLO_SC01_SH02 kf-first. Extreme close-up, 85mm equivalent, camera 20 cm above soil, 25-degree down angle from the pot's front-right, native 16:9. Use the approved M-7 hand material, approved pot/location and SH01 endpoint cell. The chipped terracotta rim frames dark soil with three main cracks. The same cell is half-buried vertically near the same stem. Only M-7's right wrist and exactly three articulated digits enter from frame-right, hovering 2 cm above the cell without contact, poised to withdraw. LOCK_GREENHOUSE and LIGHT_INVARIANT verbatim. The only golden source is beneath the soil, giving the fingertips one warm edge; no bud glow. No head, torso, second hand, extra finger, insertion, open flower, duplicate cell, text or watermark.
```

### 尾帧最终提示词

```text
Derive from SH02 v01 first. Keep the pot, rim chip, cell, soil clumps, three cracks, stem, closed bud, 85mm perspective, focus, blue-grey background and soil glow identical. Change only this: the entire right hand and wrist have withdrawn beyond frame-right, leaving no metal part in frame. The half-buried cell remains at the exact same position, angle, scale and depth; the soil glow remains the only warm source. No hand, finger, wrist, new crack, cell movement, open flower, duplicate cell, text or watermark.
```

## SH03 · 余光

当前候选：

| role | file | SHA-256 |
|---|---|---|
| first | `assets/candidates/AGLO_SC01_SH03_v02_kf-first.png` | `c65c181e1964583060073e280de01ba47f805791346569f3e3dd98d0daf070a1` |
| last | `assets/candidates/AGLO_SC01_SH03_v02_kf-last.png` | `2e663afb6da557c391ec45db00a5e500f2981901428a3a1a54587caca6dbdde9` |

### 首帧最终有效提示词

```text
AGLO_SC01_SH03 kf-first. Medium shot at flower height, camera 65 cm, 50mm equivalent, native 16:9. Use the approved M-7, greenhouse and SH02 pot state. ID_M7 verbatim. M-7 sits motionless in the right middle ground facing the closed bud screen-left; empty chest completely black; both three-finger hands rest open beside its hips. The same chipped pot and closed bud occupy left middle ground; the same cell remains small and half-buried, with light visible only beneath the soil cracks. LOCK_GREENHOUSE and LIGHT_INVARIANT verbatim. Soil is the only warm source, giving pot/M-7 only a thin warm edge. Preserve the canvas-right dent, single cyan slit and right-shoulder bag. No chest or bud glow, open flower, extra limb/finger, second object, text or watermark.
```

修订链：v01 建立坐姿构图；当前 v02 first 只把凹痕从画面左侧移到批准角色图的画面右侧。

### 尾帧最终提示词

```text
Derive from SH03 v02 first; do not regenerate M-7, the pot or greenhouse. Change only the flower and the location of the one golden source. The same closed bud is fully open as exactly five separated translucent milky-white petals with slightly chipped edges. One small stable golden light sits in the flower center and is now the only warm source. Remove all golden glow from soil and cell; keep the soil cracks dark/cool. The flower light touches only petal edges and a thin nearest rim of M-7; the chest stays black. Hold M-7 identity, pose, three-finger hands, dent, bag, pot, soil, stem, greenhouse, 50mm framing, focus, daylight, reflections and grain unchanged. No extra petal, second flower/stem/light, chest glow, extra limb/finger, text or watermark.
```

## 静态 PRE-QC 摘要

- SH01：故事、左右关系、三指、凹痕、空胸腔、唯一暖光通过；右臂跨度为已知 Amber 风险，不能静默提交视频。
- SH02：首帧三指可数；尾帧手部完全清框；电芯/土壤/盆沿缺口/光源一致，通过。
- SH03：M-7 身份与坐姿一致；首帧土下暖光、尾帧五瓣花心暖光；胸腔始终全暗，通过。
- 三组均为 1672×941 PNG，接近原生 16:9，高于 768P 输入需求；无文字、水印、人类、第二机器人、第二花盆或第二电芯。
- 六张当前 SHA-256 已写入 `project.yaml`，并由 `approvals.jsonl` 的 `EVT:asset_approved` 事件绑定；任一文件变化都会使旧批准失效。静态批准仍不授权任何 H3 请求。
