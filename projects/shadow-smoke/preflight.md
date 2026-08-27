# 《影子》真实模式测试预检

日期：2026-08-27

## 结论

文生视频和图片＋视频＋音频多参考两份脚本均已通过零费用预检。本阶段未向 ComfyUI `/prompt` 提交工作流，未调用 MiniMax H3 `/v2/video_generation`。

## 素材证据

| 素材 | 规格 | SHA-256 |
|---|---|---|
| `shadow-composition-v01.png` | 1344×768 RGB PNG | `925fe6d3fc5e1925f63c5156490af4e54c760cfe9f3c3fb43b9ea435ed9b43b6` |
| `shadow-motion-v01.mp4` | 2.000s，24fps，48 帧，H.264 | `95969f4bb4e4ecc008a32fdfae9d8fb4ff6e1883fd5306ee14db7a1255f8c54e` |
| `shadow-steps-v01.wav` | 2.000s，48kHz，单声道 PCM | `2a140defc9b80fab9b00074b69faa4cb22a40188fdd7aa050cbb266ab20cd620` |

同一生成脚本重跑后三个哈希未变，素材可复现。

## 脚本与媒体校验

- `script-t2v.yaml`：`valid=true`，解析为 `text_to_video`，5 秒，16:9，768P。
- `script-r2v.yaml`：`valid=true`，解析为 `reference_to_video`，一张图、一段视频、一段音频。
- PyAV 媒体探测：参考视频 2.000s/24fps；参考音频 2.000s；均在 schema v3 边界内。
- fake render：两份脚本各成功一次，产物明确标记 `source=fake`，网络请求 0。

## 真实 ComfyUI 与节点契约

- `/object_info` 探针：`configured=true`，`MiniMaxH3TextToVideoNode`、`MiniMaxH3ReferenceToVideoNode`、`LoadImage`、`LoadVideo`、`LoadAudio`与 `SaveVideo` 均可用；可用节点总数 833。
- 本测试素材生成的 API-format 图明确连线：
  - `LoadImage` → `reference_images.image_0`
  - `LoadVideo` → `reference_videos.video_0`
  - `LoadAudio` → `reference_audios.audio_0`
- 真实自定义节点代码的无网络载荷截取：图片转换为 PNG，视频实际调用 `save_to(MP4/H264)`，音频编码为 MP3；两项的 API role 分别是 `reference_video` 和 `reference_audio`，请求路径契约为 `/v2/video_generation`，最外层传输被截获，`network_requests=0`。
- 截获测试使用合成张量验证真实节点转换代码；本测试的实际新素材则通过哈希、媒体探测、fake staging 和 API-format 连线图验证。两类证据不混同。
- 预检后 ComfyUI 已停止。

## 回归

- Pytest：`83 passed in 6.40s`。
- Ruff lint：通过。
- Ruff format check：通过。
- `git diff --check`：通过。

## 下一闸门

1. 文生视频：需单独批准 5 秒/768P 的一次付费提交。
2. 多参考：先确认构图图当前哈希，再单独批准 5 秒/768P 的一次付费提交。
