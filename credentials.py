from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

ENV_BASE_URL = "MINIMAX_H3_BASE_URL"
ENV_TOKEN = "MINIMAX_H3_TOKEN"
DEFAULT_BASE_URL = "https://metaso.cn/api/minimax"


class CredentialConfigurationError(ValueError):
    """A stable, redacted credential configuration error."""


@dataclass(frozen=True, slots=True)
class ResolvedCredential:
    base_url: str
    token: str = field(repr=False)


def _clean(value: str | None) -> str:
    return (value or "").strip()


def base_url_origin(base_url: str) -> str:
    parsed = urlsplit(_clean(base_url))
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}"


def resolve_credentials(
    ui_base_url: str | None,
    ui_token: str | None,
    *,
    environ: Mapping[str, str] | None = None,
) -> ResolvedCredential:
    source = os.environ if environ is None else environ
    base_url = (
        _clean(source.get(ENV_BASE_URL)) or _clean(ui_base_url) or DEFAULT_BASE_URL
    )
    token = _clean(source.get(ENV_TOKEN)) or _clean(ui_token)
    if not base_url_origin(base_url):
        raise CredentialConfigurationError("MiniMax H3 base URL is invalid.")
    if not token:
        raise CredentialConfigurationError("MiniMax H3 token is missing.")
    return ResolvedCredential(base_url=base_url.rstrip("/"), token=token)


def credential_health(environ: Mapping[str, str] | None = None) -> dict[str, object]:
    source = os.environ if environ is None else environ
    base_url = _clean(source.get(ENV_BASE_URL)) or DEFAULT_BASE_URL
    origin = base_url_origin(base_url)
    return {
        "configured": bool(_clean(source.get(ENV_TOKEN)) and origin),
        "base_url_origin": origin,
    }
