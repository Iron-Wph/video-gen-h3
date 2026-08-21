from __future__ import annotations

from video_flow.models import VideoScript
from video_flow.workflow import build_t2v_workflow, build_workflow


def test_workflow_maps_script_without_a_token(valid_script_data):
    script = VideoScript.from_mapping(valid_script_data)

    workflow = build_t2v_workflow(script, "run-123")

    assert workflow["1"]["class_type"] == "MiniMaxH3KeyNode"
    assert workflow["1"]["inputs"] == {"base_url": "", "token": ""}
    assert workflow["2"]["inputs"]["prompt"] == script.prompt
    assert workflow["2"]["inputs"]["duration"] == 5
    assert workflow["2"]["inputs"]["key"] == ["1", 0]
    assert workflow["3"]["inputs"]["video"] == ["2", 0]
    assert "run-123" in workflow["3"]["inputs"]["filename_prefix"]


def test_first_frame_workflow_uses_uploaded_comfy_input(valid_script_data):
    valid_script_data.update(
        {
            "schema_version": 2,
            "generation_mode": "first_last_frame",
            "inputs": {
                "first_frame": {"path": "first.png", "sha256": "1" * 64},
            },
        }
    )
    script = VideoScript.from_mapping(valid_script_data)

    workflow = build_workflow(
        script,
        "run-i2v",
        {"first.png": "video_flow/test-project/run-i2v/first.png"},
    )

    assert workflow["2"] == {
        "class_type": "LoadImage",
        "inputs": {"image": "video_flow/test-project/run-i2v/first.png"},
    }
    assert workflow["3"]["class_type"] == "MiniMaxH3FirstLastFrameNode"
    assert workflow["3"]["inputs"]["first_frame"] == ["2", 0]
    assert workflow["4"]["inputs"]["video"] == ["3", 0]


def test_reference_workflow_preserves_image_number_order(valid_script_data):
    valid_script_data.update(
        {
            "schema_version": 2,
            "generation_mode": "reference_to_video",
            "inputs": {
                "reference_images": [
                    {
                        "path": "character.png",
                        "sha256": "1" * 64,
                        "purpose": "character_identity",
                    },
                    {
                        "path": "composition.png",
                        "sha256": "2" * 64,
                        "purpose": "composition",
                    },
                ]
            },
        }
    )
    script = VideoScript.from_mapping(valid_script_data)

    workflow = build_workflow(
        script,
        "run-r2v",
        {
            "character.png": "uploads/character.png",
            "composition.png": "uploads/composition.png",
        },
    )

    assert workflow["2"]["inputs"]["image"] == "uploads/character.png"
    assert workflow["3"]["inputs"]["image"] == "uploads/composition.png"
    generation = workflow["4"]
    assert generation["class_type"] == "MiniMaxH3ReferenceToVideoNode"
    assert generation["inputs"]["reference_images.image_0"] == ["2", 0]
    assert generation["inputs"]["reference_images.image_1"] == ["3", 0]
    assert workflow["5"]["inputs"]["video"] == ["4", 0]


def test_reference_workflow_wires_video_and_audio_autogrow_inputs(valid_script_data):
    valid_script_data.update(
        {
            "schema_version": 3,
            "generation_mode": "reference_to_video",
            "inputs": {
                "reference_videos": [
                    {
                        "kind": "video",
                        "path": "motion.mp4",
                        "sha256": "1" * 64,
                        "purpose": "motion",
                    }
                ],
                "reference_audios": [
                    {
                        "kind": "audio",
                        "path": "timing.wav",
                        "sha256": "2" * 64,
                        "purpose": "timing",
                    }
                ],
            },
        }
    )
    script = VideoScript.from_mapping(valid_script_data)

    workflow = build_workflow(
        script,
        "run-media",
        staged_media={
            "motion.mp4": "video_flow/test/run-media/01-motion.mp4",
            "timing.wav": "video_flow/test/run-media/02-timing.wav",
        },
    )

    assert workflow["2"] == {
        "class_type": "LoadVideo",
        "inputs": {"file": "video_flow/test/run-media/01-motion.mp4"},
    }
    assert workflow["3"] == {
        "class_type": "LoadAudio",
        "inputs": {"audio": "video_flow/test/run-media/02-timing.wav"},
    }
    assert workflow["4"]["inputs"]["reference_videos.video_0"] == ["2", 0]
    assert workflow["4"]["inputs"]["reference_audios.audio_0"] == ["3", 0]
