"""Turn MaxAEO task objects into the text and JSON that the tools return."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from .maxaeo_client import TERMINAL, bilingual, platform_name

TEXT_SOURCE_LIMIT = 20


def as_bool(value: Any, default: bool) -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes", "on")
    return bool(value)


def as_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        number = default
    return max(low, min(high, number))


def split_list(raw: Any) -> list[str]:
    """Comma separated text (ASCII or full-width commas) to a de-duplicated list."""
    if isinstance(raw, (list, tuple)):
        items = [str(x) for x in raw]
    else:
        items = str(raw or "").replace("，", ",").replace("、", ",").split(",")
    out: list[str] = []
    for item in items:
        item = item.strip()
        if item and item not in out:
            out.append(item)
    return out


def clean_url(url: Any) -> str:
    url = str(url or "").strip()
    return url if url.lower().startswith(("http://", "https://")) else ""


def host_of(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def normalize_domain(raw: Any) -> str:
    value = str(raw or "").strip().lower()
    if not value:
        return ""
    if "://" not in value:
        value = "http://" + value
    return host_of(value)


def references_of(task: dict) -> list[dict]:
    refs = (task.get("raw_result") or {}).get("references") or []
    out = []
    for ref in refs:
        if not isinstance(ref, dict):
            continue
        url = clean_url(ref.get("url"))
        cited = ref.get("cited")
        out.append(
            {
                "rank": ref.get("rank"),
                "title": str(ref.get("title") or ""),
                "url": url,
                "domain": str(ref.get("domain") or "") or host_of(url),
                "source": str(ref.get("source") or ""),
                # true = cited in the answer, false = found but not cited,
                # null = this platform does not say.
                "cited": cited if isinstance(cited, bool) else None,
            }
        )
    return out


def summarize_task(task: dict) -> dict:
    status = str(task.get("status") or "")
    done = status in TERMINAL
    out: dict[str, Any] = {
        "ok": True,
        "task_id": task.get("task_id") or "",
        "platform": task.get("platform") or "",
        "question": task.get("query") or "",
        "status": status,
        "done": done,
        "answer": (task.get("answer") or "") if status == "succeeded" else "",
        "references": references_of(task) if status == "succeeded" else [],
        "share_link": clean_url(task.get("share_link")),
        "credits": int(task.get("credits") or 0),
    }
    if status in ("failed", "canceled"):
        out["error_code"] = task.get("error_code") or ""
        out["error_message"] = bilingual(task.get("error_message")) or bilingual(
            (task.get("raw_result") or {}).get("error")
        )
    if not done:
        out["next_step"] = (
            "The answer is not ready yet. Call get_task_result with this task_id later. "
            "Do not ask the same question again: every new question is billed."
        )
    return out


def task_text(summary: dict) -> str:
    name = platform_name(summary["platform"])
    head = f"{name} | task {summary['task_id']} | {summary['status']}"
    if summary["status"] == "succeeded":
        lines = [f"{head} | {summary['credits']} credits", "", summary["answer"].strip() or "(empty answer)"]
        refs = summary["references"]
        if refs:
            lines += ["", "Sources:"]
            for ref in refs[:TEXT_SOURCE_LIMIT]:
                label = ref["title"] or ref["url"] or ref["domain"] or "untitled"
                link = f"[{label}]({ref['url']})" if ref["url"] else label
                mark = {True: " (cited)", False: " (not cited)"}.get(ref["cited"], "")
                lines.append(f"{ref['rank'] or '-'}. {link}{mark}")
            if len(refs) > TEXT_SOURCE_LIMIT:
                lines.append(f"... {len(refs) - TEXT_SOURCE_LIMIT} more sources in the JSON output.")
        if summary["share_link"]:
            lines += ["", f"Share link: {summary['share_link']}"]
        return "\n".join(lines)
    if summary["status"] in ("failed", "canceled"):
        reason = summary.get("error_message") or summary.get("error_code") or "no reason given"
        return f"{head}\nThe task did not succeed: {reason}\nNo credits were used."
    return (
        f"{head}\nThe answer is not ready yet. Run get_task_result with task_id {summary['task_id']} later. "
        "Do not ask again: each new question is billed."
    )


# ---------- brand visibility ----------

_ASCII_WORD = re.compile(r"^[\x00-\x7f]+$")


def mentions(text: str, names: list[str]) -> bool:
    """Case-insensitive match. ASCII names must match as whole words, so 'Max' does not hit 'Maximum'."""
    low = text.lower()
    for name in names:
        n = name.strip().lower()
        if not n:
            continue
        if _ASCII_WORD.match(n):
            if re.search(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])", low):
                return True
        elif n in low:
            return True
    return False


def domain_hits(refs: list[dict], domain: str) -> list[dict]:
    hits = []
    for ref in refs:
        host = normalize_domain(ref.get("domain")) or host_of(ref.get("url") or "")
        if host and (host == domain or host.endswith("." + domain)):
            hits.append(ref)
    return hits


def brand_row(task: dict, names: list[str], domain: str) -> dict:
    summary = summarize_task(task)
    row: dict[str, Any] = {
        "platform": summary["platform"],
        "task_id": summary["task_id"],
        "status": summary["status"],
        "mentioned": None,
        "domain_cited": None,
        "domain_urls": [],
        "share_link": summary["share_link"],
        "credits": summary["credits"],
    }
    if summary["status"] == "succeeded":
        row["mentioned"] = mentions(summary["answer"], names)
        if domain:
            hits = domain_hits(summary["references"], domain)
            # cited is null on platforms that do not mark citations; count those as cited sources.
            row["domain_cited"] = any(ref["cited"] is not False for ref in hits)
            row["domain_urls"] = [ref["url"] for ref in hits if ref["url"]][:5]
    elif summary["status"] in ("failed", "canceled"):
        row["error"] = summary.get("error_message") or summary.get("error_code") or ""
    return row


def yes_no(value: Any) -> str:
    return {True: "yes", False: "no"}.get(value, "-")


def brand_text(result: dict) -> str:
    domain = result["domain"]
    lines = [
        f"Brand: {result['brand']}",
        f"Question: {result['question']}",
        f"Estimated cost: {result['estimated_cost_credits']} credits at standard (P2) prices. Failed tasks are not billed.",
        "",
        "| Platform | Status | Mentioned |" + (" Domain cited |" if domain else "") + " Share link |",
        "|---|---|---|" + ("---|" if domain else "") + "---|",
    ]
    for row in result["platforms"]:
        cells = [platform_name(row["platform"]), row["status"], yes_no(row["mentioned"])]
        if domain:
            cells.append(yes_no(row["domain_cited"]))
        cells.append(row["share_link"] or "-")
        lines.append("| " + " | ".join(cells) + " |")
    answered = [r for r in result["platforms"] if r["status"] == "succeeded"]
    hit = [r for r in answered if r["mentioned"]]
    lines.append("")
    if answered:
        lines.append(f"Mentioned in {len(hit)} of {len(answered)} answers.")
        if domain:
            cited = [r for r in answered if r["domain_cited"]]
            lines.append(f"{domain} was cited as a source in {len(cited)} of {len(answered)} answers.")
    else:
        lines.append("No answers yet.")
    lines.append(f"Credits used so far: {result['credits_used']}.")
    for row in result["platforms"]:
        if row["status"] not in TERMINAL and row["task_id"]:
            lines.append(
                f"{platform_name(row['platform'])} is still running. Use get_task_result with task_id {row['task_id']}."
            )
        elif row.get("error"):
            lines.append(f"{platform_name(row['platform'])}: {row['error']}")
    for item in result["skipped"]:
        lines.append(f"Skipped {item['platform']}: {item['reason']}")
    lines.append("Each platform was asked once. Answers can differ between runs.")
    return "\n".join(lines)
