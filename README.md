# ComfyUI-MiniMaxH3-API

[English](./README_EN.md) | [中文](./README.md)

[MiniMax H3](https://www.minimax.io/blog/minimax-h3) 视频生成 API 的 [ComfyUI](https://github.com/comfyanonymous/ComfyUI) 自定义节点。

> **推荐搭配 [metaso.cn](https://metaso.cn/minimax-h3) 第三方 API**：同模型同规格，[MiniMax 官方](https://platform.minimaxi.com)价 **2 折**，一分时代低至 0.09 元/秒（768P 0.09 元/秒、2K 0.15 元/秒），随充随用、无需年会员。详见下文 [API 配置](#api-配置)。

本节点包让你可以直接在 ComfyUI 工作流中通过 MiniMax H3 API 生成视频。支持文生视频、首尾帧生视频、以及引用生视频（图片、视频、音频）三种生成模式。同时提供 tensor 输入和 URL 输入两种节点，你可以选择加载本地文件或直接传入公开 URL 而无需上传。

## Codex 本地工作流（本分支新增）

本分支增加了一条面向 Codex 桌面版的安全链路：Codex 在本地生成并校验 YAML 脚本，固定版本的 ComfyUI 作为 loopback 队列服务，再由本节点调用 MiniMax H3。脚本生成直接使用当前 Codex 任务，**不需要额外购买 OpenAI API**。

```text
创意 → Codex 写剧本/beat/分镜 → 批准角色图与关键帧 → 用户逐镜头批准费用
     → ComfyUI 单镜头排队 → MiniMax H3 → 本地 PyAV 硬切成片 + 可重建清单
```

当前支持 5–15 秒文生视频、首帧/可选尾帧生视频，以及最多 9 张图片、3 段视频、3 段音频的多参考生视频；多镜头 `project.yaml` 可以保存 continuity、beat/pivot、逐镜头 prompt、关键帧哈希和本地拼接参数。每个付费镜头必须单独批准，不提供 batch render，也不会自动生成下一镜头。完整安装与故障恢复见 [Codex 工作流指南](docs/CODEX_WORKFLOW.md)；从创意到剧本、角色图、分镜、逐镜头生成、拼接和模板复用的整段中文提示词见 [多镜头制作工作流](docs/MULTI_SHOT_WORKFLOW.md)。

快速无费用验证：

```bash
uv sync --project orchestrator --extra dev
uv run --project orchestrator video-flow --json comfy setup
uv run --project orchestrator video-flow --json comfy start
uv run --project orchestrator video-flow --json probe
uv run --project orchestrator video-flow render \
  examples/single-shot/script.yaml --fake --confirm-cost
uv run --project orchestrator video-flow --json project validate \
  examples/multi-shot-faceless/project.yaml
```

> Codex 模式下不要在节点 UI 或 YAML 中保存 Token。请复制 `.env.example` 为 `.env`，只在本机填写；每次真正生成前仍需审阅脚本并明确批准一次费用。

本地参考图使用 schema v2/v3：编排器先验证项目内相对路径和 SHA-256，再通过 ComfyUI `/upload/image` 上传原始字节并连接 `LoadImage`。参考视频/音频由 schema v3 校验时长、FPS、格式与哈希，按 run 隔离复制到 ComfyUI input，并分别连接 `LoadVideo`/`LoadAudio`。首帧模式最终形成 H3 `role=first_frame`；多参考模式按类型各自的 YAML 顺序形成 `Image 1..N`、`Video 1..N`、`Audio 1..N` 和对应的 `mm_file://` role。分镜九宫格仅供审阅，不能直接当视频首帧。

## 测试环境

| 组件 | 版本 |
|------|------|
| Python | 3.12.12 |
| ComfyUI | 0.30.0 |

## 节点列表

所有节点位于 `MiniMaxH3/Direct` 分类下。

| 节点 | 显示名称 | 说明 |
|------|---------|------|
| `MiniMaxH3KeyNode` | MiniMax H3 API Key | 存储 API base URL 和 bearer token，将输出连接到任意生成节点。 |
| `MiniMaxH3TextToVideoNode` | MiniMax H3 Text to Video | 通过文本提示词生成视频。 |
| `MiniMaxH3FirstLastFrameNode` | MiniMax H3 First-Last-Frame to Video | 通过首帧图片（tensor）和可选的尾帧图片（tensor）生成视频。 |
| `MiniMaxH3FirstLastFrameURLNode` | MiniMax H3 First-Last-Frame (URL) to Video | 同上，但接受图片 URL 而非 tensor。支持公开 URL、`mm_file://{file_id}` 或 data URI。 |
| `MiniMaxH3ReferenceToVideoNode` | MiniMax H3 Reference to Video | 通过引用图片、视频和音频（tensor）生成视频。最多 9 张图片、3 个视频、3 段音频。 |
| `MiniMaxH3ReferenceToVideoURLNode` | MiniMax H3 Reference (URL) to Video | 同上，但接受 URL 多行文本输入（每行一个 URL），无需上传。 |

## 安装方法

### 方式一：手动安装

1. 将本仓库克隆到 ComfyUI 的 `custom_nodes` 目录：

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/meta-sota/ComfyUI-MiniMaxH3-API.git
```

2. 安装依赖：

```bash
cd ComfyUI-MiniMaxH3-API
pip install -r requirements.txt
```

3. 重启 ComfyUI。

### 方式二：通过 ComfyUI-Manager 安装

1. 在 ComfyUI 界面中打开 ComfyUI-Manager。
2. 点击 **Install via Git URL**。
3. 输入：`https://github.com/meta-sota/ComfyUI-MiniMaxH3-API.git`
4. 点击安装，然后重启 ComfyUI。

## 示例工作流

安装后可在 ComfyUI 的工作流模板菜单中找到以下 5 个示例工作流，也可在 `workflows/` 目录中查看。

| 工作流 | 模式 | 输入方式 | 说明 |
|--------|------|---------|------|
| `minimax_h3_direct_t2v` | 文生视频 | - | 通过文本提示词生成视频。 |
| `minimax_h3_direct_i2v` | 首尾帧生视频 | Tensor | 加载本地图片作为首帧/尾帧。 |
| `minimax_h3_direct_i2v_url` | 首尾帧生视频 | URL | 直接传入图片 URL，无需上传。 |
| `minimax_h3_direct_r2v` | 引用生视频 | Tensor | 加载本地图片、视频和音频作为引用素材。 |
| `minimax_h3_direct_r2v_url` | 引用生视频 | URL | 以多行文本形式传入引用图片/视频/音频的 URL。 |

## API 配置

### 推荐：使用 metaso.cn（2 折，无需年会员）

本节点包推荐搭配 [metaso.cn](https://metaso.cn/minimax-h3) 提供的 MiniMax H3 第三方 API 使用——同模型同规格，价格为 [MiniMax 官方](https://platform.minimaxi.com)的 **2 折**（768P 0.09 元/秒、2K 0.15 元/秒），一分时代低至 0.09 元/秒，随充随用，无需年会员，768P 现已开放、与 2K 均可直接生成。

#### 价格明细

| 项目 | 价格 | 积分 |
|------|------|------|
| **输出 · 2K 视频** | 0.15 元/秒 | 17.0 积分/秒 |
| **输出 · 768P 视频** | 0.09 元/秒 | 10.2 积分/秒 |
| 输入 · 音频 | 免费 | - |
| 输入 · 图片（超出部分） | 0.05 元/张 | 5.7 积分/张 |
| 输入 · 视频素材（2K 输出） | 0.15 元/秒 | 17.0 积分/秒 |
| 输入 · 视频素材（768P 输出） | 0.09 元/秒 | 10.2 积分/秒 |

> 输入视频按输入时长及最终生成分辨率计费；积分按 4399 元 = 500000 积分的充值基准换算。768P 现已开放。

在 **MiniMax H3 API Key** 节点中填写：

- **base_url**：`https://metaso.cn/api/minimax`
- **token**：前往 [metaso.cn/minimax-h3](https://metaso.cn/minimax-h3) 注册并购买积分后获取，以 `mk-` 开头。

#### 直接调用 API（可选）

你也可以脱离 ComfyUI，用 curl 直接验证 API 是否可用：

```bash
curl --request POST \
  --url https://metaso.cn/api/minimax/v2/video_generation \
  --header 'Authorization: Bearer mk-YOUR_TOKEN_HERE' \
  --header 'Content-Type: application/json' \
  --data '
{
  "model": "MiniMax-H3",
  "content": [
    {
      "type": "text",
      "text": "史诗级太空歌剧院线预告：女舰长独自站在巨大观景窗前，最后一支舰队正在集结并跃迁离去，强光爆闪、舰桥震动，她被留在原地。"
    }
  ],
  "resolution": "2K",
  "duration": 5,
  "ratio": "16:9"
}
'
```

> 将 `mk-YOUR_TOKEN_HERE` 替换为你在 [metaso.cn/minimax-h3](https://metaso.cn/minimax-h3) 注册申请购买的 token。

### 配置凭据

在工作流中添加 **MiniMax H3 API Key** 节点，填写：

- **base_url**：你的 MiniMax H3 兼容 API 端点的 base URL（不含尾部斜杠）。
- **token**：用于 Authorization 请求头的 bearer token。

如果使用上面的 Codex 本地工作流，优先通过 ComfyUI 进程环境变量
`MINIMAX_H3_BASE_URL` 和 `MINIMAX_H3_TOKEN` 配置。环境值优先于 UI 输入，并能避免 Token 被写入工作流和 history。

### 使用的 API 端点

| 方法 | 路径 | 用途 |
|------|------|------|
| POST | `/v1/files/upload` | 上传图片/视频/音频文件（tensor 节点使用）。 |
| POST | `/v2/video_generation` | 创建视频生成任务。 |
| GET | `/v2/query/video_generation/{task_id}` | 轮询任务状态，直到视频生成完成。 |

### 兼容的 API 平台

API Key 节点中的 `base_url` 可以设置为**任何实现了 MiniMax H3 API 规范的平台**。推荐选项：

- **[metaso.cn](https://metaso.cn/minimax-h3)（推荐）**：`https://metaso.cn/api/minimax` -- MiniMax 官方价 2 折，768P 0.09 元/秒、2K 0.15 元/秒，随充随用、无需年会员。
- **MiniMax 官方 API**：`https://api.minimaxi.com`
- **自建兼容端点**：你自己实现的兼容 API 接口的服务器。

只需将 `base_url` 和 `token` 替换为你所用平台提供的值即可。

### 获取 API Key

**推荐**：前往 [metaso.cn/minimax-h3](https://metaso.cn/minimax-h3) 注册账号、购买积分，获取 `mk-` 开头的 API Key。

或使用 [MiniMax 官方平台](https://platform.minimaxi.com)创建 API Key，将平台 base URL 与 Key 填入 ComfyUI 节点。

## 使用提示

- **URL 节点**完全跳过文件上传步骤。当你的引用素材已托管在公开 URL 上，或已有 `mm_file://{file_id}` 引用时，使用 URL 节点更方便。
- **引用编号**：在 prompt 中按类型和顺序引用素材：`Image 1`、`Image 2`、`Video 1`、`Audio 1` 等。编号按类型独立计数，顺序与你的输入顺序一致。
- **多行 URL 格式**：每行一个 URL，空行会被忽略。最多 9 个图片 URL、3 个视频 URL、3 个音频 URL。
- **分辨率和时长**：分辨率可选 `768P` / `2K`，时长 5-15 秒。具体限制请查阅各平台的 MiniMax H3 API 文档。

## 相关链接

- [metaso.cn MiniMax H3（推荐第三方 API）](https://metaso.cn/minimax-h3)
- [MiniMax H3 博客](https://www.minimax.io/blog/minimax-h3)
- [MiniMax 开放平台](https://platform.minimaxi.com)
- [ComfyUI](https://github.com/comfyanonymous/ComfyUI)
- [ComfyUI-Manager](https://github.com/ltdrdata/ComfyUI-Manager)

## 开源协议

MIT
