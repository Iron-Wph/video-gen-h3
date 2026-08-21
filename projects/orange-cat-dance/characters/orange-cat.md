# CHAR-orange-cat-v01 · 角色连续性记录

## 当前状态

- 状态：已批准（2026-08-21，用户明确回复“批准”）。
- 主参考图：`orange-cat-reference-v01.png`
- 用途：锁定后续角色图、分镜图与 MiniMax H3 引用生视频中的角色身份。
- 不作为：客厅场景底板、视频首帧或尾帧。它们需要另行生成并审批。
- 生成方式：Codex 内置 `imagegen`，未使用 OpenAI API Key，未调用 MiniMax/秘塔视频接口。
- SHA-256：`1fee15a954681407783685428d6462c608ca67af0445ec7cf801b9b093a24575`

## ID_ORANGE_CAT（逐字复用）

同一只微胖成年橘色鲭鱼纹虎斑猫，圆润琥珀色眼睛，白色下巴，小片边缘清楚的白色胸毛，额头具有对称的深橘色 M 形纹，无项圈、无服装，完整自然的橘色条纹尾巴。

## 可检查身份锚点

1. 白色下巴。
2. 小片边缘清楚的白色胸毛。
3. 额头对称 M 形纹。
4. 圆润琥珀色眼睛。

任何一项消失、换边或明显改变形状，都视为角色漂移，分镜图不得进入视频生成。

## 允许变化

- 姿势、视线、景别、镜头角度。
- 客厅光线、环境与构图，但必须按场景连续性文件统一。
- 为舞蹈动作从坐姿变为后腿直立；参考图只约束身份，不约束动作。

## 禁止变化

- 不得改变脸型、眼睛颜色、虎斑纹、白下巴、白胸毛、身体比例与尾巴花纹。
- 不得添加项圈、服装、饰品、文字、标志、水印或其他动物。
- 不得出现额外肢体、融合爪、断尾或复制角色。

## MiniMax H3 绑定约定（待实现）

- 资产角色：`character_identity`
- 引用编号：`Image 1`
- 目标节点：`MiniMaxH3ReferenceToVideoNode`
- 目标 API 内容项：`type=image_url`、`role=reference_image`。
- 提示词必须明确：`Image 1 只用于锁定同一只橘猫的身份、毛色与花纹，不复制参考图的灰色背景和坐姿。`
- 本地 Tensor 路径必须经过 `/v1/files/upload`，以返回的 `mm_file://{file_id}` 写入 `/v2/video_generation` 请求。
- 在编排器实现、捕获请求测试和付费前审批完成前，不得声称本图已经被秘塔 API 使用。

## 生成提示词

```text
Use case: photorealistic-natural
Asset type: master character identity reference for a reusable AI-video workflow, later supplied to MiniMax H3 as Image 1
Primary request: Create one single photorealistic identity reference image of an adult orange mackerel tabby cat. This is not a storyboard, not a contact sheet, and not a video frame.
Scene/backdrop: seamless plain warm mid-grey studio background, empty and neutral
Subject: one slightly chubby adult orange mackerel tabby cat with round amber eyes, a white chin, a small sharply defined white chest bib, clear dark-orange mackerel stripes including a symmetrical forehead M, no collar, no clothing, full natural tail. The unique checkable identity landmarks are the white chin, small white chest bib, and symmetrical forehead M.
Pose: neutral full-body three-quarter view, sitting naturally upright on its haunches, forepaws relaxed and separated, all four paws and the complete tail visible, head turned slightly toward camera, eyes looking at camera, closed mouth, neutral expression
Style/medium: high-fidelity natural animal photography, realistic feline anatomy and fur
Composition/framing: centered single subject, entire body fills about 75 percent of a square 1:1 frame, generous clean margin around ears, paws, and tail; normal perspective with no wide-angle distortion
Lighting/mood: flat soft frontal studio light, approximately 1:1 left-to-right lighting, no directional shadow side, no rim light, neutral color
Materials/textures: crisp individual fur strands and clearly readable stripe pattern without oversharpening
Constraints: exactly one cat; identity-reference neutrality; four anatomically correct paws; one complete tail; no environmental props
Avoid: no text, no labels, no arrows, no panel borders, no grid, no collage, no watermark, no logo, no accessories, no collar, no clothing, no extra animal, no duplicated body parts, no extra limbs, no fused paws, no malformed paws, no cropped ears, no cropped paws, no cropped tail
```
