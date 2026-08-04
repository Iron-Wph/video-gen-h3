# ComfyUI-MiniMaxH3-API

[English](./README_EN.md) | [中文](./README.md)

Direct API integration for [MiniMax H3](https://www.minimax.io/blog/minimax-h3) video generation in [ComfyUI](https://github.com/comfyanonymous/ComfyUI).

This custom node pack lets you generate videos through the MiniMax H3 API directly from ComfyUI workflows. It supports text-to-video, first-last-frame-to-video, and reference-to-video (images, videos, audio) generation modes. Both tensor-based and URL-based input nodes are provided, so you can either load local files or pass public URLs without uploading.

## Tested Environment

| Component | Version |
|-----------|---------|
| Python | 3.12.12 |
| ComfyUI | 0.30.0 |

## Nodes

All nodes are in the `MiniMaxH3/Direct` category.

| Node | Display Name | Description |
|------|-------------|-------------|
| `MiniMaxH3KeyNode` | MiniMax H3 API Key | Stores the API base URL and bearer token. Connect its output to any generation node. |
| `MiniMaxH3TextToVideoNode` | MiniMax H3 Text to Video | Generate video from a text prompt. |
| `MiniMaxH3FirstLastFrameNode` | MiniMax H3 First-Last-Frame to Video | Generate video from a first frame image (tensor) and an optional last frame image (tensor). |
| `MiniMaxH3FirstLastFrameURLNode` | MiniMax H3 First-Last-Frame (URL) to Video | Same as above, but accepts image URLs instead of tensors. Supports public URLs, `mm_file://{file_id}`, or data URIs. |
| `MiniMaxH3ReferenceToVideoNode` | MiniMax H3 Reference to Video | Generate video conditioned on reference images, videos, and audio (tensors). Up to 9 images, 3 videos, 3 audio clips. |
| `MiniMaxH3ReferenceToVideoURLNode` | MiniMax H3 Reference (URL) to Video | Same as above, but accepts URLs as multiline text (one URL per line). No upload needed. |

## Installation

### Option A: Manual install

1. Clone this repo into your ComfyUI `custom_nodes` directory:

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/meta-sota/ComfyUI-MiniMaxH3-API.git
```

2. Install dependencies:

```bash
cd ComfyUI-MiniMaxH3-API
pip install -r requirements.txt
```

3. Restart ComfyUI.

### Option B: Via ComfyUI-Manager

1. Open ComfyUI-Manager in the ComfyUI interface.
2. Go to **Install via Git URL**.
3. Paste: `https://github.com/meta-sota/ComfyUI-MiniMaxH3-API.git`
4. Click Install, then restart ComfyUI.

## Example Workflows

Five example workflows are included in the `workflows/` directory and are also available in ComfyUI's workflow templates menu after installation.

| Workflow | Mode | Input Type | Description |
|----------|------|-----------|-------------|
| `minimax_h3_direct_t2v` | Text to Video | - | Generate video from a text prompt. |
| `minimax_h3_direct_i2v` | First-Last-Frame | Tensor | Load local images as first/last frames. |
| `minimax_h3_direct_i2v_url` | First-Last-Frame | URL | Pass image URLs directly, no upload needed. |
| `minimax_h3_direct_r2v` | Reference to Video | Tensor | Load local images, videos, and audio as references. |
| `minimax_h3_direct_r2v_url` | Reference to Video | URL | Pass reference image/video/audio URLs as multiline text. |

## API Configuration

### Setting up credentials

Add a **MiniMax H3 API Key** node to your workflow and fill in:

- **base_url**: The base URL of your MiniMax H3 compatible API endpoint (without trailing slash).
- **token**: Your bearer token for the Authorization header.

### API endpoints used

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/v1/files/upload` | Upload image/video/audio files (used by tensor-based nodes). |
| POST | `/v2/video_generation` | Create a video generation task. |
| GET | `/v2/query/video_generation/{task_id}` | Poll task status until the video is ready. |

### Compatible API platforms

The `base_url` in the API Key node can be set to **any platform that implements the MiniMax H3 API specification**, not just the official MiniMax endpoint. This includes:

- **Official MiniMax API**: `https://api.minimaxi.com`
- **Third-party proxy services**: Any service that proxies MiniMax H3 API calls.
- **Self-hosted compatible endpoints**: Your own server that implements the same API interface.

Simply replace the `base_url` and `token` with the values provided by your chosen platform.

### Getting an API key

1. Register at [MiniMax Platform](https://platform.minimaxi.com).
2. Create an API key in the dashboard.
3. Use the platform's base URL and your API key in the ComfyUI node.

## Usage Tips

- **URL nodes** skip the file upload step entirely. Use them when your references are already hosted on a public URL or when you have `mm_file://{file_id}` references from a prior upload.
- **Reference numbering**: In the prompt, refer to references by their type and order: `Image 1`, `Image 2`, `Video 1`, `Audio 1`, etc. The numbering is per-type and follows the order you provide them.
- **URL format for multiline inputs**: One URL per line. Empty lines are ignored. Up to 9 image URLs, 3 video URLs, and 3 audio URLs.
- **Resolution and duration**: Available options are `768P` / `2K` for resolution and 5-15 seconds for duration. Check the MiniMax H3 API docs for any platform-specific limits.

## Links

- [MiniMax H3 Blog](https://www.minimax.io/blog/minimax-h3)
- [MiniMax Platform](https://platform.minimaxi.com)
- [ComfyUI](https://github.com/comfyanonymous/ComfyUI)
- [ComfyUI-Manager](https://github.com/ltdrdata/ComfyUI-Manager)

## License

MIT
