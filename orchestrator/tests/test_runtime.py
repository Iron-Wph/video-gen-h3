from __future__ import annotations

from pathlib import Path

from video_flow.runtime import _dotenv


def test_dotenv_only_loads_minimax_keys(tmp_path: Path):
    marker = "local-" + "credential"
    (tmp_path / ".env").write_text(
        "# local only\n"
        f"MINIMAX_H3_TOKEN='{marker}'\n"
        "MINIMAX_H3_BASE_URL=https://metaso.cn/api/minimax\n"
        "UNRELATED_VALUE=ignored\n",
        encoding="utf-8",
    )
    (tmp_path / ".env").chmod(0o600)

    values = _dotenv(tmp_path)

    assert values == {
        "MINIMAX_H3_TOKEN": marker,
        "MINIMAX_H3_BASE_URL": "https://metaso.cn/api/minimax",
    }


def test_dotenv_rejects_group_or_world_readable_file(tmp_path: Path):
    path = tmp_path / ".env"
    path.write_text("MINIMAX_H3_TOKEN=local-value\n", encoding="utf-8")
    path.chmod(0o644)

    try:
        _dotenv(tmp_path)
    except RuntimeError as exc:
        assert "0600" in str(exc)
    else:
        raise AssertionError("Expected insecure .env permissions to be rejected")
