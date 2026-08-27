"""Generate deterministic, zero-cost reference media for the Shadow smoke tests."""

from __future__ import annotations

import argparse
import math
import wave
from functools import lru_cache
from pathlib import Path

import av
from PIL import Image, ImageDraw, ImageFilter

WIDTH = 1344
HEIGHT = 768
FPS = 24
VIDEO_SECONDS = 2
AUDIO_SECONDS = 2
AUDIO_RATE = 48_000


@lru_cache(maxsize=1)
def _background() -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT))
    pixels = image.load()
    for y in range(HEIGHT):
        floor = y >= 610
        for x in range(WIDTH):
            if floor:
                distance = abs(x - 672) / 672
                value = int(30 + 10 * (1 - distance) - 7 * ((y - 610) / 158))
                pixels[x, y] = (value + 4, value + 1, value)
            else:
                lamp = max(0.0, 1.0 - abs(x - 672) / 520)
                vertical = 1.0 - (y / 768) * 0.22
                grain = ((x * 17 + y * 29) % 19 - 9) * 0.35
                pixels[x, y] = (
                    int(48 + 74 * lamp * vertical + grain),
                    int(47 + 55 * lamp * vertical + grain),
                    int(43 + 32 * lamp * vertical + grain),
                )

    draw = ImageDraw.Draw(image, "RGBA")
    draw.rectangle((0, 608, WIDTH, 615), fill=(15, 14, 14, 180))
    for x in (165, 1178):
        draw.rectangle((x, 0, x + 3, 610), fill=(26, 26, 25, 70))
    draw.ellipse((430, -240, 914, 160), fill=(255, 191, 102, 18))
    return image


def _shadow_layer(center_x: int, phase: float = 0.0) -> Image.Image:
    layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer, "RGBA")
    sway = int(math.sin(phase * math.tau) * 7)
    head_y = 225
    draw.ellipse(
        (center_x - 48, head_y - 48, center_x + 48, head_y + 48), fill=(5, 5, 7, 195)
    )
    draw.polygon(
        [
            (center_x - 42, 274),
            (center_x + 40, 274),
            (center_x + 77 + sway, 476),
            (center_x - 69 + sway, 476),
        ],
        fill=(4, 4, 6, 188),
    )
    draw.polygon(
        [
            (center_x - 40, 300),
            (center_x - 78, 430),
            (center_x - 56, 438),
            (center_x + 3, 322),
        ],
        fill=(4, 4, 6, 178),
    )
    draw.polygon(
        [
            (center_x + 37, 300),
            (center_x + 72, 430),
            (center_x + 51, 438),
            (center_x - 2, 322),
        ],
        fill=(4, 4, 6, 178),
    )
    step = int(math.sin(phase * math.tau) * 18)
    draw.polygon(
        [
            (center_x - 52, 468),
            (center_x - 3, 468),
            (center_x - 18 - step, 610),
            (center_x - 67 - step, 610),
        ],
        fill=(3, 3, 5, 185),
    )
    draw.polygon(
        [
            (center_x + 3, 468),
            (center_x + 54, 468),
            (center_x + 65 + step, 610),
            (center_x + 16 + step, 610),
        ],
        fill=(3, 3, 5, 185),
    )
    return layer.filter(ImageFilter.GaussianBlur(radius=19))


def _frame(center_x: int, phase: float = 0.0) -> Image.Image:
    frame = _background().copy()
    return Image.alpha_composite(
        frame.convert("RGBA"), _shadow_layer(center_x, phase)
    ).convert("RGB")


def generate_image(path: Path) -> None:
    _frame(672).save(path, format="PNG", optimize=True)


def generate_video(path: Path) -> None:
    container = av.open(str(path), mode="w")
    stream = container.add_stream("libx264", rate=FPS)
    stream.width = WIDTH
    stream.height = HEIGHT
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": "19", "preset": "medium", "movflags": "+faststart"}
    frame_count = FPS * VIDEO_SECONDS
    for index in range(frame_count):
        progress = index / (frame_count - 1)
        eased = 1 - (1 - progress) ** 3
        center_x = round(310 + (672 - 310) * eased)
        phase = min(progress / 0.78, 1.0)
        video_frame = av.VideoFrame.from_image(_frame(center_x, phase))
        for packet in stream.encode(video_frame):
            container.mux(packet)
    for packet in stream.encode():
        container.mux(packet)
    container.close()


def generate_contact_sheet(path: Path) -> None:
    thumb_width = WIDTH // 3
    thumb_height = HEIGHT // 3
    sheet = Image.new("RGB", (thumb_width * 3, thumb_height + 44), (18, 18, 18))
    draw = ImageDraw.Draw(sheet)
    for slot, progress in enumerate((0.0, 0.5, 1.0)):
        eased = 1 - (1 - progress) ** 3
        center_x = round(310 + (672 - 310) * eased)
        frame = _frame(center_x, min(progress / 0.78, 1.0))
        sheet.paste(frame.resize((thumb_width, thumb_height)), (slot * thumb_width, 0))
        draw.text(
            (slot * thumb_width + 12, thumb_height + 12),
            f"{progress * 2:.1f}s",
            fill=(230, 230, 230),
        )
    sheet.save(path, format="PNG", optimize=True)


def generate_audio(path: Path) -> None:
    sample_count = AUDIO_RATE * AUDIO_SECONDS
    beats = (0.32, 0.92, 1.52)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(AUDIO_RATE)
        payload = bytearray()
        for index in range(sample_count):
            time = index / AUDIO_RATE
            value = 0.0
            for beat in beats:
                delta = time - beat
                if 0 <= delta <= 0.18:
                    envelope = math.exp(-delta * 28.0)
                    value += 0.42 * envelope * math.sin(math.tau * 78.0 * delta)
                    value += 0.16 * envelope * math.sin(math.tau * 142.0 * delta)
            sample = max(-1.0, min(1.0, value))
            integer = int(sample * 32767)
            payload.extend(integer.to_bytes(2, "little", signed=True))
        output.writeframes(payload)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    generate_image(args.output_dir / "shadow-composition-v01.png")
    generate_video(args.output_dir / "shadow-motion-v01.mp4")
    generate_contact_sheet(args.output_dir / "shadow-motion-contact-sheet-v01.png")
    generate_audio(args.output_dir / "shadow-steps-v01.wav")


if __name__ == "__main__":
    main()
