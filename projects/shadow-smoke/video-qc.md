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

`SHADOW_T2V` 作为真实文生视频冒烟测试通过。轻微入画延迟不需要付费重做。多参考模式仍处于未批准状态，本次不自动提交。
