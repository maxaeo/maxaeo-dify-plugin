from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from .common import client_from, emit, emit_error
from .maxaeo_client import MAX_QUESTION_CHARS, MAX_SERVER_WAIT, MaxAEOError
from .results import as_bool, as_int, summarize_task, task_text

DEFAULT_WAIT = 240
MAX_WAIT = 300


class AskAIPlatformTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        client = client_from(self)
        question = str(tool_parameters.get("question") or "").strip()
        platform = str(tool_parameters.get("platform") or "chatgpt").strip().lower()
        wait = as_bool(tool_parameters.get("wait"), True)
        max_wait = as_int(tool_parameters.get("max_wait_seconds"), DEFAULT_WAIT, 0, MAX_WAIT)

        if not question:
            yield from emit_error(self, "Question is required.")
            return
        if len(question) > MAX_QUESTION_CHARS:
            yield from emit_error(self, f"Question is too long. The limit is {MAX_QUESTION_CHARS} characters.")
            return

        deadline = client.now() + (max_wait if wait else 0)
        try:
            task = client.submit(
                platform,
                question,
                wait_seconds=min(MAX_SERVER_WAIT, max_wait) if wait else 0,
                deadline=deadline,
            )
            if wait:
                task = client.wait(task, deadline)
        except MaxAEOError as exc:
            yield from emit_error(self, exc, client.base_url)
            return

        summary = summarize_task(task)
        yield from emit(self, task_text(summary), summary)
