"""Helpers shared by the tools. No Tool subclasses here: Dify loads exactly one per tool file."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from dify_plugin.entities.tool import ToolInvokeMessage

from .maxaeo_client import DEFAULT_BASE_URL, MaxAEOClient, MaxAEOError, explain


def client_from(tool: Any) -> MaxAEOClient:
    creds = tool.runtime.credentials or {}
    return MaxAEOClient(creds.get("api_key", ""), creds.get("base_url"))


def emit(tool: Any, text: str, payload: dict) -> Generator[ToolInvokeMessage, None, None]:
    yield tool.create_text_message(text)
    yield tool.create_json_message(payload)


def emit_error(
    tool: Any, error: MaxAEOError | str, base_url: str = "", **extra: Any
) -> Generator[ToolInvokeMessage, None, None]:
    if isinstance(error, MaxAEOError):
        message = explain(error, base_url or DEFAULT_BASE_URL)
        payload = {"ok": False, "error_code": error.ret, "error": message, **extra}
    else:
        message = error
        payload = {"ok": False, "error_code": 0, "error": message, **extra}
    yield tool.create_text_message(message)
    yield tool.create_json_message(payload)
