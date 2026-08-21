from __future__ import annotations

import hashlib

import pytest

import video_flow.media as media_module
from video_flow.errors import VideoFlowError
from video_flow.media import MediaMetadata
from video_flow.schema import load_script


def test_valid_script_loads(valid_script_data, write_script):
    script = load_script(write_script(valid_script_data))

    assert script.project_id == "test-project"
    assert script.duration_seconds == 5
    assert script.resolution == "768P"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("duration_seconds", 16),
        ("resolution", "4K"),
        ("ratio", "adaptive"),
        ("output_name", "unsafe/name.mp4"),
    ],
)
def test_invalid_field_reports_path(valid_script_data, write_script, field, value):
    valid_script_data[field] = value

    with pytest.raises(VideoFlowError) as raised:
        load_script(write_script(valid_script_data))

    assert raised.value.error_type == "/errors/script-invalid"
    assert raised.value.extra == {
        "event": "EVT:script_validation_failed",
        "project_id": "test-project",
        "error_path": f"$['{field}']",
    }


def test_extra_field_is_rejected(valid_script_data, write_script):
    valid_script_data["token"] = "must-not-be-accepted"

    with pytest.raises(VideoFlowError) as raised:
        load_script(write_script(valid_script_data))

    assert raised.value.exit_code == 2
    assert raised.value.extra == {
        "event": "EVT:script_validation_failed",
        "project_id": "test-project",
        "error_path": "$",
    }


def test_v2_first_frame_script_validates_local_image_hash(valid_script_data, write_script):
    image_bytes = b"synthetic-png-reference"
    script_path = write_script(valid_script_data)
    image_path = script_path.parent / "first-frame.png"
    image_path.write_bytes(image_bytes)
    valid_script_data.update(
        {
            "schema_version": 2,
            "generation_mode": "first_last_frame",
            "inputs": {
                "first_frame": {
                    "path": image_path.name,
                    "sha256": hashlib.sha256(image_bytes).hexdigest(),
                }
            },
        }
    )

    script = load_script(write_script(valid_script_data))

    assert script.generation_mode == "first_last_frame"
    assert script.inputs.first_frame is not None
    assert script.inputs.first_frame.path == "first-frame.png"


def test_reference_hash_mismatch_has_stable_reference_error(valid_script_data, write_script):
    script_path = write_script(valid_script_data)
    (script_path.parent / "first-frame.png").write_bytes(b"real-image")
    valid_script_data.update(
        {
            "schema_version": 2,
            "generation_mode": "first_last_frame",
            "inputs": {
                "first_frame": {
                    "path": "first-frame.png",
                    "sha256": "0" * 64,
                }
            },
        }
    )

    with pytest.raises(VideoFlowError) as raised:
        load_script(write_script(valid_script_data))

    assert raised.value.error_type == "/errors/reference-invalid"
    assert "SHA-256" in raised.value.detail


def test_reference_path_cannot_escape_project(valid_script_data, write_script, tmp_path):
    outside = tmp_path.parent / "outside-reference.png"
    outside.write_bytes(b"outside")
    valid_script_data.update(
        {
            "schema_version": 2,
            "generation_mode": "first_last_frame",
            "inputs": {
                "first_frame": {
                    "path": "../outside-reference.png",
                    "sha256": hashlib.sha256(b"outside").hexdigest(),
                }
            },
        }
    )

    with pytest.raises(VideoFlowError) as raised:
        load_script(write_script(valid_script_data))

    assert raised.value.error_type == "/errors/reference-invalid"


def test_v3_reference_video_and_audio_are_locally_probed(
    valid_script_data,
    write_script,
    make_video,
    make_audio,
):
    script_path = write_script(valid_script_data)
    video = make_video(script_path.parent / "motion.mp4", duration=2.0, fps=24)
    audio = make_audio(script_path.parent / "voice.wav", duration=2.0)
    valid_script_data.update(
        {
            "schema_version": 3,
            "generation_mode": "reference_to_video",
            "prompt": "Use the movement from Video 1 and timing from Audio 1.",
            "inputs": {
                "reference_videos": [
                    {
                        "kind": "video",
                        "path": video.name,
                        "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                        "purpose": "motion",
                    }
                ],
                "reference_audios": [
                    {
                        "kind": "audio",
                        "path": audio.name,
                        "sha256": hashlib.sha256(audio.read_bytes()).hexdigest(),
                        "purpose": "timing",
                    }
                ],
            },
        }
    )

    script = load_script(write_script(valid_script_data))

    assert script.inputs.reference_videos[0].path == "motion.mp4"
    assert script.inputs.reference_audios[0].path == "voice.wav"


def test_v3_audio_alone_is_rejected_by_schema(valid_script_data, write_script, make_audio):
    script_path = write_script(valid_script_data)
    audio = make_audio(script_path.parent / "voice.wav", duration=2.0)
    valid_script_data.update(
        {
            "schema_version": 3,
            "generation_mode": "reference_to_video",
            "inputs": {
                "reference_audios": [
                    {
                        "kind": "audio",
                        "path": audio.name,
                        "sha256": hashlib.sha256(audio.read_bytes()).hexdigest(),
                        "purpose": "voice",
                    }
                ]
            },
        }
    )

    with pytest.raises(VideoFlowError) as raised:
        load_script(write_script(valid_script_data))

    assert raised.value.error_type == "/errors/script-invalid"


def test_v3_video_fps_is_rejected_before_render(
    valid_script_data,
    write_script,
    make_video,
):
    script_path = write_script(valid_script_data)
    video = make_video(script_path.parent / "fast.mp4", duration=2.0, fps=61)
    valid_script_data.update(
        {
            "schema_version": 3,
            "generation_mode": "reference_to_video",
            "inputs": {
                "reference_videos": [
                    {
                        "kind": "video",
                        "path": video.name,
                        "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                        "purpose": "camera",
                    }
                ]
            },
        }
    )

    with pytest.raises(VideoFlowError) as raised:
        load_script(write_script(valid_script_data))

    assert raised.value.error_type == "/errors/media-invalid"
    assert "FPS" in raised.value.detail


@pytest.mark.parametrize("fps", [23.975, 60.001])
def test_v3_video_fps_exact_boundary_is_enforced(
    tmp_path,
    valid_script_data,
    write_script,
    make_video,
    monkeypatch,
    fps,
):
    script_path = write_script(valid_script_data)
    video = make_video(script_path.parent / "boundary.mp4", duration=2.0, fps=24)
    valid_script_data.update(
        {
            "schema_version": 3,
            "generation_mode": "reference_to_video",
            "inputs": {
                "reference_videos": [
                    {
                        "kind": "video",
                        "path": video.name,
                        "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                        "purpose": "camera",
                    }
                ]
            },
        }
    )
    monkeypatch.setattr(
        media_module,
        "probe_media",
        lambda _path, *, kind: MediaMetadata(kind=kind, duration_seconds=2.0, fps=fps),
    )

    with pytest.raises(VideoFlowError) as raised:
        load_script(write_script(valid_script_data))

    assert raised.value.error_type == "/errors/media-invalid"
    assert "FPS" in raised.value.detail
