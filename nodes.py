import uuid
from io import BytesIO

import torch
from typing_extensions import override

from comfy_api.latest import IO, ComfyExtension, Types
from comfy_api_nodes.apis.minimax import (
    Hailuo03AudioContent,
    Hailuo03AudioContentUrl,
    Hailuo03ImageContent,
    Hailuo03ImageContentUrl,
    Hailuo03TextContent,
    Hailuo03VideoContent,
    Hailuo03VideoContentUrl,
)
from comfy_api_nodes.util import (
    validate_image_aspect_ratio,
    validate_image_dimensions,
    validate_string,
)
from comfy_api_nodes.util.conversions import (
    audio_ndarray_to_bytesio,
    audio_tensor_to_contiguous_ndarray,
    tensor_to_bytesio,
)

from .api_client import MinimaxH3Key, run_task, upload_file

# A custom io type carrying the base_url + token from the Key node to the
# generation nodes. Both sides use the same io_type string so they connect.
MiniMaxH3KeyType = IO.Custom("MINIMAX_H3_KEY")

CATEGORY = "MiniMaxH3/Direct"
RESOLUTION_OPTIONS = ["768P", "2K"]
RATIO_OPTIONS = ["adaptive", "16:9", "4:3", "1:1", "3:4", "9:16", "21:9"]
# t2v (text-only) cannot use "adaptive"; ratio must be explicit.
T2V_RATIO_OPTIONS = ["16:9", "4:3", "1:1", "3:4", "9:16", "21:9"]


async def _upload_image(key: MinimaxH3Key, image: torch.Tensor) -> str:
    img_io = tensor_to_bytesio(image)
    return await upload_file(key, img_io, img_io.name)


async def _upload_video(key: MinimaxH3Key, video) -> str:
    video_io = BytesIO()
    video.save_to(video_io, format=Types.VideoContainer.MP4, codec=Types.VideoCodec.H264)
    return await upload_file(key, video_io, f"{uuid.uuid4()}.mp4")


async def _upload_audio(key: MinimaxH3Key, audio) -> str:
    sample_rate = int(audio["sample_rate"])
    waveform = audio["waveform"]
    audio_np = audio_tensor_to_contiguous_ndarray(waveform)
    audio_io = audio_ndarray_to_bytesio(audio_np, sample_rate, "mp3", "libmp3lame")
    return await upload_file(key, audio_io, f"{uuid.uuid4()}.mp3")


class MiniMaxH3KeyNode(IO.ComfyNode):
    """Stores the base URL and bearer token for your MiniMax H3 service and
    passes them to the downstream generation nodes."""

    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="MiniMaxH3KeyNode",
            display_name="MiniMax H3 API Key",
            category=CATEGORY,
            description="Credentials for your MiniMax H3 service. Connect the output to the generation nodes.",
            inputs=[
                IO.String.Input(
                    "base_url",
                    default="https://metaso.cn/api/minimax",
                    tooltip="Base URL of your MiniMax H3 service, without a trailing slash.",
                ),
                IO.String.Input(
                    "token",
                    default="",
                    tooltip="Bearer token used in the Authorization header.",
                ),
            ],
            outputs=[
                MiniMaxH3KeyType.Output(),
            ],
        )

    @classmethod
    def execute(cls, base_url, token) -> IO.NodeOutput:
        if not token:
            raise ValueError("MiniMax H3 token is required.")
        if not base_url:
            raise ValueError("MiniMax H3 base_url is required.")
        return IO.NodeOutput(MinimaxH3Key(base_url, token))


class MiniMaxH3TextToVideoNode(IO.ComfyNode):
    """Generate a video from a text prompt using the MiniMax H3 model."""

    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="MiniMaxH3TextToVideoNode",
            display_name="MiniMax H3 Text to Video",
            category=CATEGORY,
            description="Generate video from a text prompt using the MiniMax H3 model.",
            inputs=[
                MiniMaxH3KeyType.Input("key"),
                IO.String.Input("prompt", multiline=True, default="", tooltip="Text description of the video."),
                IO.Combo.Input("resolution", options=RESOLUTION_OPTIONS, default="768P", tooltip="Output resolution."),
                IO.Combo.Input("ratio", options=T2V_RATIO_OPTIONS, default="16:9", tooltip="Aspect ratio of the output video. Required for text-to-video (cannot be adaptive)."),
                IO.Int.Input("duration", default=5, min=4, max=15, step=1, display_mode=IO.NumberDisplay.slider, tooltip="Duration in seconds (4-15)."),
                IO.Int.Input("seed", default=42, min=0, max=4294967295, step=1, display_mode=IO.NumberDisplay.number, control_after_generate=True, tooltip="Random seed."),
                IO.Boolean.Input("watermark", default=False, advanced=True, tooltip="Add an AIGC watermark to the video."),
            ],
            outputs=[IO.Video.Output()],
        )

    @classmethod
    async def execute(cls, key, prompt, resolution, ratio, duration, seed, watermark) -> IO.NodeOutput:
        validate_string(prompt, field_name="prompt", min_length=1)
        content = [Hailuo03TextContent(text=prompt)]
        return await run_task(key, content, resolution, duration, ratio, seed, watermark)


class MiniMaxH3FirstLastFrameNode(IO.ComfyNode):
    """Generate a video from a first frame and an optional last frame image."""

    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="MiniMaxH3FirstLastFrameNode",
            display_name="MiniMax H3 First-Last-Frame to Video",
            category=CATEGORY,
            description="Generate video from a first frame and optional last frame image using MiniMax H3. The aspect ratio follows the supplied images.",
            inputs=[
                MiniMaxH3KeyType.Input("key"),
                IO.String.Input("prompt", multiline=True, default="", tooltip="Text description of the video."),
                IO.Image.Input("first_frame", tooltip="First frame image."),
                IO.Image.Input("last_frame", optional=True, tooltip="Optional last frame image."),
                IO.Combo.Input("resolution", options=RESOLUTION_OPTIONS, default="768P", tooltip="Output resolution."),
                IO.Int.Input("duration", default=5, min=4, max=15, step=1, display_mode=IO.NumberDisplay.slider, tooltip="Duration in seconds (4-15)."),
                IO.Int.Input("seed", default=42, min=0, max=4294967295, step=1, display_mode=IO.NumberDisplay.number, control_after_generate=True, tooltip="Random seed."),
                IO.Boolean.Input("watermark", default=False, advanced=True, tooltip="Add an AIGC watermark to the video."),
            ],
            outputs=[IO.Video.Output()],
        )

    @classmethod
    async def execute(cls, key, prompt, first_frame, resolution, duration, seed, watermark, last_frame=None) -> IO.NodeOutput:
        validate_string(prompt, field_name="prompt", min_length=1)
        for frame in (first_frame, last_frame):
            if frame is not None:
                validate_image_aspect_ratio(frame, (2, 5), (5, 2), strict=False)
                validate_image_dimensions(frame, min_width=256, min_height=256)
        content = [Hailuo03TextContent(text=prompt)]
        first_url = await _upload_image(key, first_frame)
        content.append(
            Hailuo03ImageContent(image_url=Hailuo03ImageContentUrl(url=first_url), role="first_frame")
        )
        if last_frame is not None:
            last_url = await _upload_image(key, last_frame)
            content.append(
                Hailuo03ImageContent(image_url=Hailuo03ImageContentUrl(url=last_url), role="last_frame")
            )
        return await run_task(key, content, resolution, duration, None, seed, watermark)


class MiniMaxH3ReferenceToVideoNode(IO.ComfyNode):
    """Generate a video conditioned on reference images, videos, and audio.

    Refer to the references in the prompt by their order: 'Image 1', 'Image 2',
    'Video 1', 'Audio 1', and so on.
    """

    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="MiniMaxH3ReferenceToVideoNode",
            display_name="MiniMax H3 Reference to Video",
            category=CATEGORY,
            description="Generate video conditioned on reference images, videos, and audio using MiniMax H3.",
            inputs=[
                MiniMaxH3KeyType.Input("key"),
                IO.String.Input(
                    "prompt",
                    multiline=True,
                    default="",
                    tooltip="Text description. Refer to references by order: 'Image 1', 'Video 1', 'Audio 1', etc.",
                ),
                IO.Autogrow.Input(
                    "reference_images",
                    optional=True,
                    template=IO.Autogrow.TemplatePrefix(
                        input=IO.Image.Input("reference_image", tooltip="Reference image."),
                        prefix="image_",
                        min=0,
                        max=9,
                    ),
                    tooltip="Up to 9 reference images, referred to in the prompt as 'Image 1'..'Image 9'.",
                ),
                IO.Autogrow.Input(
                    "reference_videos",
                    optional=True,
                    template=IO.Autogrow.TemplatePrefix(
                        input=IO.Video.Input("reference_video", tooltip="Reference video (2-15s each)."),
                        prefix="video_",
                        min=0,
                        max=3,
                    ),
                    tooltip="Up to 3 reference videos, referred to in the prompt as 'Video 1'..'Video 3'. 15s total.",
                ),
                IO.Autogrow.Input(
                    "reference_audios",
                    optional=True,
                    template=IO.Autogrow.TemplatePrefix(
                        input=IO.Audio.Input("reference_audio", tooltip="Reference audio (2-15s each)."),
                        prefix="audio_",
                        min=0,
                        max=3,
                    ),
                    tooltip="Up to 3 reference audios, referred to in the prompt as 'Audio 1'..'Audio 3'. 15s total.",
                ),
                IO.Combo.Input("resolution", options=RESOLUTION_OPTIONS, default="768P", tooltip="Output resolution."),
                IO.Combo.Input("ratio", options=RATIO_OPTIONS, default="adaptive", tooltip="Aspect ratio of the output video."),
                IO.Int.Input("duration", default=5, min=4, max=15, step=1, display_mode=IO.NumberDisplay.slider, tooltip="Duration in seconds (4-15)."),
                IO.Int.Input("seed", default=42, min=0, max=4294967295, step=1, display_mode=IO.NumberDisplay.number, control_after_generate=True, tooltip="Random seed."),
                IO.Boolean.Input("watermark", default=False, advanced=True, tooltip="Add an AIGC watermark to the video."),
            ],
            outputs=[IO.Video.Output()],
        )

    @classmethod
    async def execute(
        cls,
        key,
        prompt,
        resolution,
        ratio,
        duration,
        seed,
        watermark,
        reference_images=None,
        reference_videos=None,
        reference_audios=None,
    ) -> IO.NodeOutput:
        validate_string(prompt, field_name="prompt", min_length=1)
        reference_images = reference_images or {}
        reference_videos = reference_videos or {}
        reference_audios = reference_audios or {}

        if not reference_images and not reference_videos:
            raise ValueError("At least one reference image or video is required.")

        for i, image in enumerate(reference_images.values(), 1):
            if image is None:
                continue
            validate_image_aspect_ratio(image, (2, 5), (5, 2), strict=False)
            validate_image_dimensions(image, min_width=256, min_height=256)

        total_video_duration = 0.0
        for i, video in enumerate(reference_videos.values(), 1):
            if video is None:
                continue
            try:
                fps = float(video.get_frame_rate())
            except Exception:
                fps = 0.0
            if fps and not (23.9 <= fps <= 60.5):
                raise ValueError(f"Reference video {i} is {fps:.2f} FPS. Supported range is 23.976-60 FPS.")
            try:
                dur = video.get_duration()
            except Exception:
                continue
            if dur < 1.8:
                raise ValueError(f"Reference video {i} is too short: {dur:.1f}s. Minimum is 2 seconds.")
            total_video_duration += dur
        if total_video_duration > 15.1:
            raise ValueError(f"Total reference video duration is {total_video_duration:.1f}s. Maximum is 15 seconds.")

        total_audio_duration = 0.0
        for i, audio in enumerate(reference_audios.values(), 1):
            if audio is None:
                continue
            dur = int(audio["waveform"].shape[-1]) / int(audio["sample_rate"])
            if dur < 1.8:
                raise ValueError(f"Reference audio {i} is too short: {dur:.1f}s. Minimum is 2 seconds.")
            total_audio_duration += dur
        if total_audio_duration > 15.1:
            raise ValueError(f"Total reference audio duration is {total_audio_duration:.1f}s. Maximum is 15 seconds.")

        content = [Hailuo03TextContent(text=prompt)]
        for image in reference_images.values():
            if image is None:
                continue
            url = await _upload_image(key, image)
            content.append(
                Hailuo03ImageContent(image_url=Hailuo03ImageContentUrl(url=url), role="reference_image")
            )
        for video in reference_videos.values():
            if video is None:
                continue
            url = await _upload_video(key, video)
            content.append(Hailuo03VideoContent(video_url=Hailuo03VideoContentUrl(url=url)))
        for audio in reference_audios.values():
            if audio is None:
                continue
            url = await _upload_audio(key, audio)
            content.append(Hailuo03AudioContent(audio_url=Hailuo03AudioContentUrl(url=url)))

        return await run_task(key, content, resolution, duration, ratio, seed, watermark)


class MiniMaxH3FirstLastFrameURLNode(IO.ComfyNode):
    """Generate a video from first/last frame image URLs using MiniMax H3.
    Supports public URLs, mm_file://{file_id}, or data URIs — no upload needed."""

    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="MiniMaxH3FirstLastFrameURLNode",
            display_name="MiniMax H3 First-Last-Frame (URL) to Video",
            category=CATEGORY,
            description="Generate video from first frame and optional last frame image URLs using MiniMax H3. Supports public URLs, mm_file://, or data URIs.",
            inputs=[
                MiniMaxH3KeyType.Input("key"),
                IO.String.Input("prompt", multiline=True, default="", tooltip="Text description of the video."),
                IO.String.Input("first_frame_url", default="", tooltip="Public URL of the first frame image. Also supports mm_file://{file_id} or data:image/...;base64,..."),
                IO.String.Input("last_frame_url", default="", tooltip="Optional URL of the last frame image.", advanced=True),
                IO.Combo.Input("resolution", options=RESOLUTION_OPTIONS, default="768P", tooltip="Output resolution."),
                IO.Int.Input("duration", default=5, min=4, max=15, step=1, display_mode=IO.NumberDisplay.slider, tooltip="Duration in seconds (4-15)."),
                IO.Int.Input("seed", default=42, min=0, max=4294967295, step=1, display_mode=IO.NumberDisplay.number, control_after_generate=True, tooltip="Random seed."),
                IO.Boolean.Input("watermark", default=False, advanced=True, tooltip="Add an AIGC watermark to the video."),
            ],
            outputs=[IO.Video.Output()],
        )

    @classmethod
    async def execute(cls, key, prompt, first_frame_url, resolution, duration, seed, watermark, last_frame_url="") -> IO.NodeOutput:
        validate_string(prompt, field_name="prompt", min_length=1)
        validate_string(first_frame_url, field_name="first_frame_url", min_length=1)
        content = [Hailuo03TextContent(text=prompt)]
        content.append(
            Hailuo03ImageContent(image_url=Hailuo03ImageContentUrl(url=first_frame_url), role="first_frame")
        )
        if last_frame_url:
            content.append(
                Hailuo03ImageContent(image_url=Hailuo03ImageContentUrl(url=last_frame_url), role="last_frame")
            )
        return await run_task(key, content, resolution, duration, None, seed, watermark)


class MiniMaxH3ReferenceToVideoURLNode(IO.ComfyNode):
    """Generate a video conditioned on reference image, video, and audio URLs.

    Supports public URLs, mm_file://{file_id}, or data URIs - no upload needed.
    Refer to the references in the prompt by their order: 'Image 1', 'Image 2',
    'Video 1', 'Audio 1', and so on.
    """

    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="MiniMaxH3ReferenceToVideoURLNode",
            display_name="MiniMax H3 Reference (URL) to Video",
            category=CATEGORY,
            description="Generate video conditioned on reference image, video, and audio URLs using MiniMax H3. "
            "Supports public URLs, mm_file://, or data URIs. No upload needed.",
            inputs=[
                MiniMaxH3KeyType.Input("key"),
                IO.String.Input(
                    "prompt",
                    multiline=True,
                    default="",
                    tooltip="Text description. Refer to references by order: 'Image 1', 'Video 1', 'Audio 1', etc.",
                ),
                IO.String.Input(
                    "reference_image_urls",
                    multiline=True,
                    default="",
                    tooltip="Reference image URLs, one per line. Up to 9. "
                    "Referred to in the prompt as 'Image 1'..'Image 9'. "
                    "Supports public URLs, mm_file://{file_id}, or data URIs.",
                ),
                IO.String.Input(
                    "reference_video_urls",
                    multiline=True,
                    default="",
                    advanced=True,
                    tooltip="Reference video URLs, one per line. Up to 3, 2-15s each, 15s total. "
                    "Referred to in the prompt as 'Video 1'..'Video 3'.",
                ),
                IO.String.Input(
                    "reference_audio_urls",
                    multiline=True,
                    default="",
                    advanced=True,
                    tooltip="Reference audio URLs, one per line. Up to 3, 2-15s each, 15s total. "
                    "Referred to in the prompt as 'Audio 1'..'Audio 3'. "
                    "Cannot be used without a reference image or video.",
                ),
                IO.Combo.Input("resolution", options=RESOLUTION_OPTIONS, default="768P", tooltip="Output resolution."),
                IO.Combo.Input("ratio", options=RATIO_OPTIONS, default="adaptive", tooltip="Aspect ratio of the output video."),
                IO.Int.Input("duration", default=5, min=4, max=15, step=1, display_mode=IO.NumberDisplay.slider, tooltip="Duration in seconds (4-15)."),
                IO.Int.Input("seed", default=42, min=0, max=4294967295, step=1, display_mode=IO.NumberDisplay.number, control_after_generate=True, tooltip="Random seed."),
                IO.Boolean.Input("watermark", default=False, advanced=True, tooltip="Add an AIGC watermark to the video."),
            ],
            outputs=[IO.Video.Output()],
        )

    @classmethod
    async def execute(
        cls,
        key,
        prompt,
        reference_image_urls,
        resolution,
        ratio,
        duration,
        seed,
        watermark,
        reference_video_urls="",
        reference_audio_urls="",
    ) -> IO.NodeOutput:
        validate_string(prompt, field_name="prompt", min_length=1)

        image_urls = [u.strip() for u in reference_image_urls.strip().splitlines() if u.strip()]
        video_urls = [u.strip() for u in reference_video_urls.strip().splitlines() if u.strip()]
        audio_urls = [u.strip() for u in reference_audio_urls.strip().splitlines() if u.strip()]

        if not image_urls and not video_urls:
            raise ValueError("At least one reference image or video URL is required.")

        content = [Hailuo03TextContent(text=prompt)]
        for url in image_urls:
            content.append(
                Hailuo03ImageContent(image_url=Hailuo03ImageContentUrl(url=url), role="reference_image")
            )
        for url in video_urls:
            content.append(Hailuo03VideoContent(video_url=Hailuo03VideoContentUrl(url=url)))
        for url in audio_urls:
            content.append(Hailuo03AudioContent(audio_url=Hailuo03AudioContentUrl(url=url)))

        return await run_task(key, content, resolution, duration, ratio, seed, watermark)


class MiniMaxH3DirectExtension(ComfyExtension):
    @override
    async def get_node_list(self) -> list[type[IO.ComfyNode]]:
        return [
            MiniMaxH3KeyNode,
            MiniMaxH3TextToVideoNode,
            MiniMaxH3FirstLastFrameNode,
            MiniMaxH3FirstLastFrameURLNode,
            MiniMaxH3ReferenceToVideoNode,
            MiniMaxH3ReferenceToVideoURLNode,
        ]


async def comfy_entrypoint() -> MiniMaxH3DirectExtension:
    return MiniMaxH3DirectExtension()
