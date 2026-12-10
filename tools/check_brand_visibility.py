from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from .common import client_from, emit, emit_error
from .maxaeo_client import MAX_QUESTION_CHARS, POLL_INTERVAL, TERMINAL, MaxAEOClient, MaxAEOError, explain
from .results import as_bool, as_int, brand_row, brand_text, normalize_domain, split_list

DEFAULT_PLATFORMS = "doubao,deepseek,chatgpt,perplexity"
MAX_PLATFORMS = 8
MAX_PARALLEL = 5
DEFAULT_WAIT = 240
MAX_WAIT = 300


def run_check(
    client: MaxAEOClient,
    *,
    brand: str,
    aliases: list[str],
    domain: str,
    question: str,
    platforms: list[str],
    wait: bool,
    max_wait: int,
) -> dict:
    """Validate, price, submit (at most 5 at a time), poll, and score. Raises MaxAEOError
    only for problems found before anything was submitted."""
    catalog = {it.get("platform"): it for it in client.list_platforms()}
    unknown = [p for p in platforms if p not in catalog]
    if unknown:
        raise MaxAEOError(
            0,
            f"Unknown platform ID: {', '.join(unknown)}. Valid IDs: {', '.join(sorted(catalog)) or 'none'}.",
        )
    skipped = [
        {"platform": p, "reason": "under maintenance, not submitted"}
        for p in platforms
        if catalog[p].get("platform_status") == "maintenance"
    ]
    targets = [p for p in platforms if catalog[p].get("platform_status") != "maintenance"]
    if not targets:
        raise MaxAEOError(0, "All selected platforms are under maintenance. Run list_platforms and pick others.")
    cost = sum(int(catalog[p].get("p2_credits") or 0) for p in targets)

    deadline = client.now() + (max_wait if wait else 0)
    tasks: dict[str, dict] = {}
    errors: dict[str, str] = {}

    def submit(platform: str) -> None:
        try:
            tasks[platform] = client.submit(platform, question, deadline=deadline)
        except MaxAEOError as exc:
            errors[platform] = explain(exc, client.base_url)

    with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(targets))) as pool:
        list(pool.map(submit, targets))

        def refresh(platform: str) -> None:
            try:
                tasks[platform] = client.get_task(tasks[platform]["task_id"], retries=0)
            except MaxAEOError:
                pass  # keep the last known state

        while wait:
            pending = [p for p, t in tasks.items() if t.get("status") not in TERMINAL]
            remaining = deadline - client.now()
            if not pending or remaining <= 0:
                break
            client.sleep(min(POLL_INTERVAL, remaining))
            list(pool.map(refresh, pending))

    names = [brand, *aliases]
    rows = []
    for p in targets:
        if p in tasks:
            rows.append(brand_row(tasks[p], names, domain))
        else:
            rows.append(
                {
                    "platform": p,
                    "task_id": "",
                    "status": "not_submitted",
                    "mentioned": None,
                    "domain_cited": None,
                    "domain_urls": [],
                    "share_link": "",
                    "credits": 0,
                    "error": errors.get(p, ""),
                }
            )
    return {
        "ok": True,
        "brand": brand,
        "aliases": aliases,
        "domain": domain,
        "question": question,
        "estimated_cost_credits": cost,
        "credits_used": sum(r["credits"] for r in rows if r["status"] == "succeeded"),
        "platforms": rows,
        "skipped": skipped,
    }


class CheckBrandVisibilityTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        client = client_from(self)
        brand = str(tool_parameters.get("brand") or "").strip()
        question = str(tool_parameters.get("question") or "").strip()
        aliases = [a for a in split_list(tool_parameters.get("aliases")) if a != brand]
        domain = normalize_domain(tool_parameters.get("domain"))
        platforms = [p.lower() for p in split_list(tool_parameters.get("platforms") or DEFAULT_PLATFORMS)]
        platforms = list(dict.fromkeys(platforms))
        wait = as_bool(tool_parameters.get("wait"), True)
        max_wait = as_int(tool_parameters.get("max_wait_seconds"), DEFAULT_WAIT, 0, MAX_WAIT)

        if not brand:
            yield from emit_error(self, "Brand is required.")
            return
        if not question:
            yield from emit_error(self, "Question is required.")
            return
        if len(question) > MAX_QUESTION_CHARS:
            yield from emit_error(self, f"Question is too long. The limit is {MAX_QUESTION_CHARS} characters.")
            return
        if not platforms:
            yield from emit_error(self, "Choose at least one platform.")
            return
        if len(platforms) > MAX_PLATFORMS:
            yield from emit_error(
                self,
                f"Too many platforms ({len(platforms)}). Choose up to {MAX_PLATFORMS} per check. Nothing was submitted.",
            )
            return

        try:
            result = run_check(
                client,
                brand=brand,
                aliases=aliases,
                domain=domain,
                question=question,
                platforms=platforms,
                wait=wait,
                max_wait=max_wait,
            )
        except MaxAEOError as exc:
            yield from emit_error(self, exc, client.base_url)
            return
        yield from emit(self, brand_text(result), result)
