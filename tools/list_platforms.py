from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from .common import client_from, emit, emit_error
from .maxaeo_client import MaxAEOError, platform_name


def platform_rows(items: list[dict]) -> list[dict]:
    rows = []
    for it in items:
        has_stats = bool(it.get("has_stats"))
        rows.append(
            {
                "platform": it.get("platform") or "",
                "name": platform_name(it.get("platform") or ""),
                "region": it.get("region") or "",
                "status": it.get("platform_status") or "",
                "p1_credits": int(it.get("p1_credits") or 0),
                "p2_credits": int(it.get("p2_credits") or 0),
                # null when there were no finished tasks in the last 24 hours
                "success_rate_24h": round(float(it.get("success_rate") or 0), 4) if has_stats else None,
            }
        )
    return rows


def platforms_text(rows: list[dict]) -> str:
    if not rows:
        return "No platforms are available for this account."
    lines = [
        "Platforms (credits per successful task; P2 is the standard price used by this plugin):",
        "",
        "| Platform | ID | Region | Status | P2 | P1 | 24h success |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        rate = f"{r['success_rate_24h']:.0%}" if r["success_rate_24h"] is not None else "no data"
        lines.append(
            f"| {r['name']} | {r['platform']} | {r['region']} | {r['status']} | "
            f"{r['p2_credits']} | {r['p1_credits']} | {rate} |"
        )
    lines.append("")
    lines.append("Platforms in maintenance cannot take new questions. Degraded platforms work but can be slower.")
    return "\n".join(lines)


class ListPlatformsTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        client = client_from(self)
        try:
            rows = platform_rows(client.list_platforms())
        except MaxAEOError as exc:
            yield from emit_error(self, exc, client.base_url)
            return
        yield from emit(self, platforms_text(rows), {"ok": True, "platforms": rows})
