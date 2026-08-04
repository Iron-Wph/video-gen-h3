# ComfyUI-MiniMaxH3-API

[English](./README.md) | [中文](./README_CN.md)

[MiniMax H3](https://www.minimax.io/blog/minimax-h3) 视频生成 API 的 [ComfyUI](https://github.com/comfyanonymous/ComfyUI) 自定义节点。

本节点包让你可以直接在 ComfyUI 工作流中通过 MiniMax H3 API 生成视频。支持文生视频、首尾帧生视频、以及引用生视频（图片、视频、音频）三种生成模式。同时提供 tensor 输入和 URL 输入两种节点，你可以选择加载本地文件或直接传入公开 URL 而无需上传。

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

### 配置凭据

在工作流中添加 **MiniMax H3 API Key** 节点，填写：

- **base_url**：你的 MiniMax H3 兼容 API 端点的 base URL（不含尾部斜杠）。
- **token**：用于 Authorization 请求头的 bearer token。

### 使用的 API 端点

| 方法 | 路径 | 用途 |
|------|------|------|
| POST | `/v1/files/upload` | 上传图片/视频/音频文件（tensor 节点使用）。 |
| POST | `/v2/video_generation` | 创建视频生成任务。 |
| GET | `/v2/query/video_generation/{task_id}` | 轮询任务状态，直到视频生成完成。 |

### 兼容的 API 平台

API Key 节点中的 `base_url` 可以设置为**任何实现了 MiniMax H3 API 规范的平台**，不仅限于 MiniMax 官方端点。包括：

- **MiniMax 官方 API**：`https://api.minimaxi.com`
- **第三方代理服务**：任何代理 MiniMax H3 API 调用的服务。
- **自建兼容端点**：你自己实现的兼容 API 接口的服务器。

只需将 `base_url` 和 `token` 替换为你所用平台提供的值即可。

### 获取 API Key

1. 在 [MiniMax 开放平台](https://platform.minimaxi.com)注册账号。
2. 在控制台创建 API Key。
3. 将平台的 base URL 和你的 API Key 填入 ComfyUI 节点。

## 使用提示

- **URL 节点**完全跳过文件上传步骤。当你的引用素材已托管在公开 URL 上，或已有 `mm_file://{file_id}` 引用时，使用 URL 节点更方便。
- **引用编号**：在 prompt 中按类型和顺序引用素材：`Image 1`、`Image 2`、`Video 1`、`Audio 1` 等。编号按类型独立计数，顺序与你的输入顺序一致。
- **多行 URL 格式**：每行一个 URL，空行会被忽略。最多 9 个图片 URL、3 个视频 URL、3 个音频 URL。
- **分辨率和时长**：分辨率可选 `768P` / `2K`，时长 5-15 秒。具体限制请查阅各平台的 MiniMax H3 API 文档。

## 相关链接

- [MiniMax H3 博客](https://www.minimax.io/blog/minimax-h3)
- [MiniMax 开放平台](https://platform.minimaxi.com)
- [ComfyUI](https://github.com/comfyanonymous/ComfyUI)
- [ComfyUI-Manager](https://github.com/ltdrdata/ComfyUI-Manager)

## 开源协议

MIT
