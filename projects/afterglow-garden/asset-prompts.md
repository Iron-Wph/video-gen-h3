# 《余光》阶段 B 静态素材候选

> 生成方式：Codex 内建 `imagegen`；不依赖 OpenAI API key。
> 状态：角色 v02 与场景 v01 已由用户于 2026-08-23 批准；批准只绑定下列 SHA-256。
> H3 创建请求：0；ComfyUI queue：0；视频生成：0。

## 1. M-7 角色主参考

- 当前候选：`assets/candidates/AGLO_CHAR-m7_v02_ref-body.png`
- 规格：1672×941 PNG，原生 16:9 横幅
- SHA-256：`3af4cfde129e04d9c95bfdd0b901981c7747848e03383377049a248650a48517`
- 用途：后续 SH01/SH03 身份参考，不作为剧情首帧。
- 人工预检：单一机器人、完整全身、单条青色传感器窄缝、三角凹痕、空且全暗的六边形胸腔、污黑黄铜四肢、暗绿帆布包均清楚；无剧情场景、文字或暖光。最终是否接受由用户决定。
- 修订记录：v01 的三角凹痕位于画面左侧，与角色的解剖左颞不符；v02 以 v01 为编辑目标，只把凹痕移到画面右侧。v01 保留为被取代的审计候选，SHA-256 为 `18cd2f9563a627322e1a3633f9387c25784a276c0255c4f273362aebdd286843`。

### 基础生成提示词（v01）

```text
Use case: stylized-concept
Asset type: film character master reference, AGLO_CHAR-m7_v01_ref-body candidate
Primary request: Create one clean, production-ready full-body character reference of M-7, a small old rooftop-greenhouse maintenance robot. This is a neutral identity anchor for later AI-video keyframes, not a story scene.
Identity lock (preserve exactly in all later prompts): M-7，一台约 60 厘米高的老旧温室维护机器人，米白掉漆珐瑯圆顶头壳，单条水平青色传感器窄缝，左颞有三角凹痕，污黑黄铜四肢，右肩斜挎暗绿帆布工具包。
Subject details: compact 60 cm-tall proportions; off-white chipped enamel domed head shell; one narrow horizontal cyan sensor slit with no eyes or mouth; clearly visible triangular dent on the robot's left temple; soot-darkened articulated brass arms and legs; exactly three metal fingers on each hand; dark green worn canvas tool satchel crossing from the right shoulder; an open empty hexagonal chest cavity with no glowing cell inside, no cables spilling out.
Pose: single robot only, standing in a relaxed neutral three-quarter front view, facing slightly toward camera-left; both arms resting at its sides, hands separated from the body and fully countable; feet on the same ground line; full body entirely visible.
Scene/backdrop: plain seamless middle-grey studio background, no greenhouse and no props.
Style/medium: restrained mechanical-fairytale cinematic concept art with believable practical materials, realistic surface wear, coherent industrial design, suitable as an identity reference for image-to-video.
Composition/framing: landscape 16:9; robot centered; subject occupies about 80% of frame height; mild telephoto/normal perspective with no wide-angle distortion; generous clean margin around silhouette.
Lighting/mood: flat neutral frontal daylight around 5600K, roughly 1:1 lit side to shadow side, no directional shadow side, no rim light, no dramatic glow.
Color palette: off-white enamel, blackened brass, dark green canvas, one restrained cyan sensor slit; neutral grey background.
Materials/textures: chipped enamel paint, oxidized soot-darkened brass joints, frayed canvas edges, light grime from years of greenhouse work.
Constraints: one consistent robot, one head, two arms, two legs, exactly three fingers on each hand; left-temple triangular dent clearly visible; sensor slit remains a single straight cyan line; open chest cavity is empty and completely dark; tool bag remains on right shoulder.
Avoid: text, labels, numerals, logos, watermark, additional views or panels, callout arrows, extra robot, human, plant, flowerpot, glowing battery, warm light, neon, glossy chrome, weapons, cute facial features, eyes, mouth, oversized head, extra limbs, extra fingers, fused fingers.
```

### 单点修订提示词（v01 → 当前 v02）

```text
Use case: precise-object-edit / identity-preserve
Input image: Image 1 is the edit target and must remain the master character reference.
Primary request: Keep Image 1 completely identical except for the triangular dent on the domed head shell. Remove the triangular dent currently visible on the LEFT SIDE OF THE CANVAS. Place one identical triangular dent on the RIGHT SIDE OF THE CANVAS, which is M-7's anatomical left temple in this frontal view.
Invariants: preserve the exact same robot identity, head shape, single cyan sensor slit, body proportions, empty dark hexagonal chest cavity, chipped off-white enamel, blackened brass limbs, exactly three fingers per hand, right-shoulder dark green canvas satchel, pose, framing, grey seamless background, neutral flat lighting, colors, texture, and every existing object position.
Change only: the dent location, from canvas-left to canvas-right. Exactly one triangular dent total.
Constraints: do not mirror or flip the entire image; do not move or redesign the satchel or strap; do not alter the sensor slit; no additional marks shaped like triangles; no text, labels, logos, watermark, extra limbs, extra fingers, or background changes.
```

## 2. 无角色温室场景底板

- 文件：`assets/candidates/AGLO_LOC-greenhouse_v01_plate-wide.png`
- 规格：1672×941 PNG，原生 16:9 横幅
- SHA-256：`8d6089c7db5e3dad23f604a08281c22362cc73ce5691d5f0325fe2d6ec97cac6`
- 用途：锁定场景材质、空间关系、花盆位置和环境光；后续镜头从此底板衍生，不重新生成温室。
- 人工预检：无角色；单一花盆位于左侧、右侧留出 M-7 工作区；玻璃穹顶、水汽、生锈钢框、断电水培槽、软管、闭合花蕾与蓝灰天光均可见；无黄金暖光、文字或城市灯光。最终是否接受由用户决定。

### 最终提示词

```text
Use case: stylized-concept
Asset type: empty film location master plate, AGLO_LOC-greenhouse_v01_plate-wide candidate
Primary request: Create an empty master location plate for a restrained mechanical-fairytale short film. This image must establish one repeatable rooftop greenhouse set for later AI-video keyframes; no character and no story action.
Location lock (preserve exactly in all later prompts): 城市高层屋顶上的老式圆顶温室，生锈细钢框、带蓝灰冷凝水的玻璃顶、断电的破损水培槽、滴水的透明软管与少量枯叶；地面只有一只潮湿素烧陶盆作为主体。
Scene details: interior of an old domed rooftop greenhouse before sunrise; thin rusted steel ribs curve over condensation-covered blue-grey glass; several broken, powerless dark-green hydroponic troughs line the far wall; one transparent hose hangs from a trough with a single water droplet; a few dry leaves on the damp floor. Exactly one damp unglazed terracotta flowerpot, about 28 cm in diameter, sits in the lower-left third; a distinct chip is visible on the pot's front-right rim; inside is dark brown soil with exactly three dry cracks and one thin tea-green stem ending in a tightly closed wilted bud. Keep a clear empty working area on the right side where M-7 will later be placed.
Style/medium: cinematic production-design concept plate with believable practical materials and restrained mechanical-fairytale realism; visually compatible with a weathered off-white enamel and blackened-brass maintenance robot.
Composition/framing: native landscape 16:9; wide shot from the greenhouse entrance side, eye-level for a 60 cm robot, camera height about 80 cm, 35mm equivalent; pot fixed in the lower-left third; clear floor and negative space in the right middle ground; curved greenhouse ribs establish depth; no city lights visible outside.
Lighting/mood: pre-sunrise blue-grey daylight diffused through damaged wet glass, large and soft, approximately 2:1 lit side to shadow side with detail retained; far end about 1.5 stops darker; no direct sunlight, no warm practical light, no glowing object, no lens flare.
Color palette: blue-grey glass, dark weathered green paint, wet brown soil and terracotta, rusted steel, sparse dead olive leaves; low saturation.
Materials/textures: realistic condensation beads, rust, peeling paint, damp concrete, matte terracotta, soft water reflections; subtle fine film grain.
Constraints: empty room, exactly one pot, one stem, one closed bud; pot remains left and empty placement zone remains right; greenhouse geometry must feel physically repeatable; all equipment visibly unpowered.
Avoid: robot, human, animal, second pot, second flower, open blossom, battery, golden light, ceiling lamps, neon, direct orange sunrise, mirror chrome, large cable bundles, futuristic holograms, city signage, rendered text, numbers, logos, watermark, frame border.
```

## 3. 批准记录与语义

- 2026-08-23：用户在看到角色 v02 与场景 v01 的绝对路径预览及 SHA-256 后明确回复“批准”。
- 已批准角色 SHA-256：`3af4cfde129e04d9c95bfdd0b901981c7747848e03383377049a248650a48517`
- 已批准场景 SHA-256：`8d6089c7db5e3dad23f604a08281c22362cc73ce5691d5f0325fe2d6ec97cac6`

- 批准角色图：只锁定角色候选文件及其 SHA-256。
- 批准场景图：只锁定场景候选文件及其 SHA-256。
- 两张已批准，现已生成三个镜头首/尾帧候选；关键帧仍需另行逐组批准。
- 本阶段的任何批准都不授权 ComfyUI 排队或 MiniMax H3 视频费用。
