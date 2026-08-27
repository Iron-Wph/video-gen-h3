# 《影子》真实视频 QC

## SHADOW_T2V

- 日期：2026-08-27
- 模式：`text_to_video`
- 请求：5 秒，16:9，768P，无水印
- run ID：`859140d9-cd31-4094-96fb-0a3bf5d2fbb2`
- ComfyUI prompt ID：`271bcebc-6918-433f-bcff-fb060198e2fd`
- MiniMax H3 task ID：`2092940391995293696`
- 提交次数：1
- 自动重试：0
- 远端结果：`succeeded`
- 本地产物：`runs/859140d9-cd31-4094-96fb-0a3bf5d2fbb2/shadow-t2v-recovered.mp4`
- 视频 SHA-256：`355d7215362481db72860a4ba2472bae77fff5a5d318e5a0a34f1a0c267bc815`
- 媒体规格：1344×768，H.264，24fps，124 帧，容器 5.175s，AAC 音轨

## 恢复证据

MiniMax H3 远端任务已正常创建并运行。ComfyUI 在第 57.58 秒的某次轮询中遇到 `ClientConnectorError: Cannot connect to host metaso.cn:443`，因而本地 `run.json` 记为 `failed`。随后只对原 task ID 发起幂等 GET 查询，远端返回 `succeeded` 和既有视频 URL。下载该既有结果时没有新建任务。

本地 run 的原始失败记录未被覆写；同目录 `recovery.json` 单独记录远端 task ID、产物哈希和 `new_generation_submitted=false`。

## 画面检查

| 检查项 | 结果 | 证据 |
|---|---|---|
| 场景与光源 | 通过 | 暗色走廊、磨砂墙与中央暖色顶灯在全片稳定 |
| 主动作 | 通过 | 人影从左侧进入，向中央移动并减速 |
| 终态 | 通过 | 约 4 秒到达中央，末尾约 1 秒保持 |
| 镜头稳定性 | 通过 | 机位固定，无推拉、摇移或切镜 |
| 主体约束 | 通过 | 没有实体人物、可识别人脸、文字或标识 |
| 时序偏差 | 轻微 | 前约 1 秒人影还未进入画面，比脚本设定稍晚 |

## 结论

`SHADOW_T2V` 作为真实文生视频冒烟测试通过。轻微入画延迟不需要付费重做。

## SHADOW_R2V

- 日期：2026-08-27
- 模式：`reference_to_video`
- 请求：5 秒，16:9，768P，无水印
- 参考绑定：1 张构图图＋2 秒运动视频＋2 秒节拍音频
- run ID：`6188c623-01ae-4487-b743-5b947a7faeb5`
- ComfyUI prompt ID：`0b7d89f5-bbf8-4109-bef2-277377f3e86f`
- MiniMax H3 task ID：`2092945504522358784`
- 远端提交次数：1
- 自动重试：0
- 结果：`succeeded`
- 本地产物：`runs/6188c623-01ae-4487-b743-5b947a7faeb5/shadow-r2v-multiref.mp4`
- 视频 SHA-256：`df15ee2a0205a649589f395847feea76526a36ae4758d682d13aa1d0d78dc5e8`
- 媒体规格：1344×768，H.264，24fps，124 帧，容器 5.175s，AAC 音轨
- 耗时：158.335s

### 提交前修复

首次本地调用在媒体 staging 阶段以 `/errors/media-stage-failed` 退出，run `67aeac1f-db57-4d3a-aa3d-9c84381566fa` 的 `prompt_id=null`，ComfyUI queue 和 H3 创建请求均为 0。原因是真实 ComfyUI 图片上传会先创建 run input 目录，而视频/音频 staging 随后错误要求同一目录不存在。修复改为先 staging 媒体、再向同一 run 目录上传图片，并增加真实磁盘副作回归测试。完整套件 `84 passed in 5.74s`，Ruff 通过；修复提交 `8f3ecc9`。

修复后用当前三个真实素材执行本地 ComfyUI 预检：同一 run 目录中有 3 个文件，分别连接 `reference_images.image_0`、`reference_videos.video_0`、`reference_audios.audio_0`；预检未提交 `/prompt`，H3 创建请求 0。

### 参考使用证据

| 参考 | 结果 | 证据 |
|---|---|---|
| Image 1 构图 | 通过 | 输出复现磨砂墙、中央暖色顶灯光池、模糊细长人影和暗色地面 |
| Video 1 运动 | 通过 | 影子从画面左侧向中央移动，在前约 2 秒到达中央后保持；这与 2 秒运动参考比文本中的 3.5 秒节奏更接近 |
| Audio 1 时序 | 通过 | 输出音轨三个主峰位于 0.325/0.925/1.525s，与参考音频完全一致；前 2 秒归一化相关系数 `0.982931` |
| 镜头与终态 | 通过 | 机位固定，人影到达中央后保持到片尾，无实体人物和文字 |

### 结论

`SHADOW_R2V` 真实多参考冒烟测试通过。图片、视频与音频三类参考都在最终视频中留下可观察或可测量证据，不需要付费重做。
