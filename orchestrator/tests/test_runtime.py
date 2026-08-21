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

    values = _dotenv(tmp_path)

    assert values == {
        "MINIMAX_H3_TOKEN": marker,
        "MINIMAX_H3_BASE_URL": "https://metaso.cn/api/minimax",
    }
