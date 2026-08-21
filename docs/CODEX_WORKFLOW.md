# Codex 驱动的本地视频工作流

这条链路不需要购买额外的 OpenAI API：

1. Codex 桌面任务负责理解创意、修改本地 YAML 脚本和执行命令。
2. 本机 ComfyUI 只负责工作流排队、状态监控和调用自定义节点，不加载视频模型。
3. MiniMax H3 的实际生成发生在配置的远程服务中，只有最后的 `render --confirm-cost` 会产生生成请求和潜在费用。

当前支持一次生成一个 5–15 秒付费镜头：schema v1 文生视频，schema v2 首帧/可选尾帧与多参考图片，schema v3 多参考图片/视频/音频；`project.yaml` 在这些单镜头任务之上提供 beat/pivot 分镜、关键帧批准、严格逐镜头费用确认、安全模板与本地 H.264/AAC 拼接。完整多镜头流程和可复制提示词见 [多镜头制作工作流](MULTI_SHOT_WORKFLOW.md)。

## 1. 首次安装

在仓库根目录执行：

```bash
uv sync --project orchestrator --extra dev
uv run --project orchestrator video-flow --json comfy setup
uv run --project orchestrator video-flow --json comfy start
uv run --project orchestrator video-flow --json probe
```

预期 probe 中：

- `MiniMaxH3KeyNode`、`MiniMaxH3TextToVideoNode`、`MiniMaxH3FirstLastFrameNode`、`MiniMaxH3ReferenceToVideoNode`、`LoadImage`、`SaveVideo` 都为 `true`；
- `missing_nodes` 与 `missing_supported_nodes` 均为空；
- 尚未配置 Token 时，`configured` 为 `false`，这是正常的。

固定运行时是 ComfyUI `v0.30.0`、提交
`b1693ecba9f5b65f8c80ab36b195ab963ec92413`、Python 3.12。首次安装会下载 PyTorch 等基础运行库，但不会下载本地视频模型。本机实测约占 1.4GB 磁盘，空闲进程约 539MiB 内存；不同机器会有差异。

## 2. 只在本机配置 Token

复制模板：

```bash
cp .env.example .env
chmod 600 .env
```

用本地编辑器填写 `.env` 中的 `MINIMAX_H3_TOKEN`。不要把 Token 发到 Codex 聊天、写进 YAML、粘进命令参数或提交到 Git。

如果 ComfyUI 已启动，环境变量不会自动热更新，需要重启：

```bash
uv run --project orchestrator video-flow --json comfy stop
uv run --project orchestrator video-flow --json comfy start
uv run --project orchestrator video-flow --json probe
```

此时 `configured` 应为 `true`。健康端点只暴露布尔值和服务 origin，不返回 Token 的内容、前缀、长度或哈希。

## 3. 让 Codex 生成本地脚本

如果要从一个创意自主设计完整剧本、角色图、分镜和多个镜头，请直接使用 [多镜头制作工作流](MULTI_SHOT_WORKFLOW.md) 的整段提示词。下面保留的是最小单镜头入口。

可在 Codex 中直接复制以下提示词：

```text
请为当前 MiniMax H3 项目制作一个单镜头文生视频脚本。
先根据我的创意修改 examples/single-shot/script.yaml，只允许使用 schema_version=1，
时长 5–15 秒、比例从 16:9/4:3/1:1/3:4/9:16/21:9 中选择，
分辨率只用 768P 或 2K。提示词要描述一个连续镜头，不要多镜头剪辑。
修改后运行 video-flow validate，并向我展示最终 prompt、时长、比例、分辨率、
watermark 和输出文件名。此阶段禁止运行 render，禁止调用任何付费 API。
我的创意是：<在这里写创意>
```

Codex 生成脚本后，手动确认：

- prompt 是你真正想生成的画面；
- 时长、分辨率和账户价格可接受；
- `watermark` 和输出文件名正确；
- 脚本中没有 Token。

也可自行校验：

```bash
uv run --project orchestrator video-flow --json validate examples/single-shot/script.yaml
```

引用图片脚本使用 `schema_version: 2`。每张图片必须写项目目录内的相对路径与完整 SHA-256；角色图标为 `character_identity`，构图/首帧图标为 `composition`。首帧模式把图片真正接到 `MiniMaxH3FirstLastFrameNode.first_frame`；多参考模式按 YAML 数组顺序接到 `MiniMaxH3ReferenceToVideoNode`，提示词用 `Image 1`、`Image 2` 对应引用。不要把九宫格审阅图当作首帧。

橘猫项目的无费用校验示例：

```bash
uv run --project orchestrator video-flow --json validate \
  projects/orange-cat-dance/script-i2v.yaml
uv run --project orchestrator video-flow --json validate \
  projects/orange-cat-dance/script-r2v.yaml
```

## 4. 付费门：每次只批准一个任务或一个镜头

只有准备生成时，才在 Codex 中明确发送：

```text
我已审阅 examples/single-shot/script.yaml，并确认当前服务账户余额和费用。
批准仅提交这一个脚本一次；运行前再次显示 prompt 和参数。
如果提交失败或超时，不得自动重提，先报告 run_id 和 prompt_id。
```

对应命令是：

```bash
uv run --project orchestrator video-flow render \
  examples/single-shot/script.yaml \
  --confirm-cost
```

CLI 在提交前会完成 Schema、节点契约和凭证探测。`POST /prompt` 不自动重试；WebSocket 断线后只通过 history 恢复，避免重复提交。成功产物和脱敏记录位于：

```text
projects/<project_id>/runs/<run_id>/
```

查看记录：

```bash
uv run --project orchestrator video-flow status \
  projects/<project_id>/runs/<run_id>/run.json
```

多镜头项目必须使用 `project render-shot <project.yaml> <shot_id> --confirm-cost`；一次确认只授权该 `shot_id`，`project next` 只展示候选而不会提交。

## 5. 无费用演练

要验证整条本地逻辑而不连接 ComfyUI 或 MiniMax：

```bash
uv run --project orchestrator video-flow render \
  examples/single-shot/script.yaml \
  --fake \
  --confirm-cost
```

`--fake` 只生成一个非真实视频的 MP4 标记文件，网络请求计数为 0。

多镜头端到端零费用测试会改用可解码的本地合成 MP4，以便继续验证 PyAV 成片；详见 [多镜头制作工作流](MULTI_SHOT_WORKFLOW.md#7-零费用验证)。

## 6. 常见故障与恢复

- `configured=false`：检查本机 `.env`，然后执行 `comfy stop` 与 `comfy start`。不要把 Token 发到聊天中排查。
- `missing_nodes` 非空：重新执行 `comfy setup`，重启后再 probe；查看 `.runtime/comfyui.log`。
- `/errors/comfy-unreachable`：先运行 `comfy start`，再用 `lsof -nP -iTCP:8188 -sTCP:LISTEN` 确认只监听 `127.0.0.1`。
- `timed_out`：不要直接再次 render。运行 `video-flow status <run.json> --recover` 只查询 ComfyUI history 并下载已完成产物，不会重新提交。
- 生成失败：保留 `run_id`、`prompt_id` 和脱敏错误；修复原因后仍需重新取得一次明确的费用批准。
- 结束服务：执行 `uv run --project orchestrator video-flow --json comfy stop`。

## 7. 开发验证

```bash
cd orchestrator
uv run ruff format --check src tests ../credentials.py ../routes.py
uv run ruff check src tests ../credentials.py ../routes.py
uv run pytest -q
```

任何 ComfyUI 或节点升级都应先通过无费用 `probe` 和本地集成测试，不能把付费生成当作第一项兼容性测试。
