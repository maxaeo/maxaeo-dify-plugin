from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from .common import client_from, emit, emit_error
from .maxaeo_client import MaxAEOError
from .results import summarize_task, task_text


class GetTaskResultTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        client = client_from(self)
        task_id = str(tool_parameters.get("task_id") or "").strip()
        if not task_id.startswith("task_") or len(task_id) > 64:
            yield from emit_error(self, "Enter a task ID that starts with task_ (up to 64 characters).")
            return
        try:
            task = client.get_task(task_id)
        except MaxAEOError as exc:
            yield from emit_error(self, exc, client.base_url, task_id=task_id)
            return
        summary = summarize_task(task)
        yield from emit(self, task_text(summary), summary)
