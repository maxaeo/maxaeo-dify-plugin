"""Small client for the MaxAEO Developer API.

Rules this client follows (from the MaxAEO docs):
- Every endpoint is POST with a JSON object body; extra fields are rejected (ret 1001).
- HTTP 200 is returned for business errors too. Success is ret == 1, data in data.ent.
- msg / error_message are JSON strings like {"zh": "...", "en": "..."}.
- The body is JSON even when Content-Type says text/plain.
- /task/submit is not idempotent. When the outcome is unknown, look the task up with
  /task/key/list before submitting again, and submit again at most once.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

import requests

VERSION = "0.0.1"
USER_AGENT = f"maxaeo-dify-plugin/{VERSION}"

BASE_URLS = {
    "https://maxaeo.ai/geoapi/geodata/developer": "https://maxaeo.ai",
    "https://maxaeo.cn/geoapi/geodata/developer": "https://maxaeo.cn",
}
DEFAULT_BASE_URL = "https://maxaeo.ai/geoapi/geodata/developer"

TERMINAL = {"succeeded", "failed", "canceled"}
BUSY = {1024, 1025}
READ_TIMEOUT = 30
POLL_INTERVAL = 15
MAX_QUESTION_CHARS = 4096
MAX_SERVER_WAIT = 120

PLATFORM_NAMES = {
    "doubao": "Doubao",
    "deepseek": "DeepSeek",
    "kimi": "Kimi",
    "yuanbao": "Tencent Yuanbao",
    "qianwen": "Qwen",
    "wenxin": "ERNIE Bot",
    "zhipu": "Zhipu Qingyan",
    "xunfei": "iFlytek Spark",
    "metaso": "Metaso AI Search",
    "xiaohongshu": "Xiaohongshu Diandian",
    "chatgpt": "ChatGPT",
    "gemini": "Gemini",
    "claude": "Claude",
    "perplexity": "Perplexity",
    "copilot": "Copilot",
    "grok": "Grok",
    "google-ai-mode": "Google AI Mode",
    "google-ai-overview": "Google AI Overviews",
}


def platform_name(platform: str) -> str:
    return PLATFORM_NAMES.get(platform, platform)


def parse_i18n(raw: Any) -> tuple[str, str]:
    """Return (en, zh) from a {"zh","en"} JSON string. Falls back to the raw text."""
    if isinstance(raw, dict):
        data = raw
    else:
        text = str(raw or "").strip()
        if not text:
            return "", ""
        try:
            data = json.loads(text)
        except ValueError:
            return text, text
        if not isinstance(data, dict):
            return text, text
    en = str(data.get("en") or "").strip()
    zh = str(data.get("zh") or "").strip()
    return en or zh, zh or en


def bilingual(raw: Any) -> str:
    en, zh = parse_i18n(raw)
    if en and zh and en != zh:
        return f"{en} ({zh})"
    return en or zh


class MaxAEOError(Exception):
    """A request-level error. ret is the API code; ret 0 means a local or network problem."""

    def __init__(self, ret: int, message: str, *, http_status: int | None = None):
        self.ret = ret
        self.http_status = http_status
        self.message = message
        super().__init__(message)

    @classmethod
    def from_response(cls, ret: Any, msg: Any) -> MaxAEOError:
        try:
            code = int(ret)
        except (TypeError, ValueError):
            code = -1
        return cls(code, bilingual(msg) or f"MaxAEO returned error {code}.")


class UnknownOutcome(Exception):
    """The request may or may not have reached MaxAEO (timeout, dropped connection, 5xx, ret -1)."""


def site_of(base_url: str) -> str:
    return BASE_URLS.get(base_url, "https://maxaeo.ai")


def explain(error: MaxAEOError, base_url: str = DEFAULT_BASE_URL) -> str:
    """User-facing text for an error, with a next step."""
    site = site_of(base_url)
    hints = {
        1001: "The request was rejected as invalid.",
        1003: "The account behind this API key needs attention. Contact support@maxaeo.ai.",
        1022: "Developer API billing is not enabled for this account. Contact support@maxaeo.ai.",
        1023: f"Not enough credits for this request. Top up at {site}/developers/pricing",
        1024: "Too many tasks are running on this account. Try again in a minute.",
        1025: "Too many submissions in the last minute. Try again in a minute.",
        1029: "This platform is not available or is under maintenance. Run list_platforms and pick another one.",
        1030: f"The MaxAEO API key is missing, invalid, disabled, or expired. Check it at {site}/developers/",
        1031: "Task not found, or it belongs to another account. Check the task ID.",
    }
    hint = hints.get(error.ret)
    if error.ret == 0 or hint is None:
        return error.message
    if error.message and error.ret not in (1023, 1030):
        return f"{hint} MaxAEO says: {error.message}"
    return hint


class MaxAEOClient:
    def __init__(
        self,
        api_key: str,
        base_url: str | None = None,
        *,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] | None = None,
        now: Callable[[], float] | None = None,
    ) -> None:
        self.api_key = str(api_key or "").strip()
        base = str(base_url or "").strip().rstrip("/")
        # Only the two documented hosts are allowed.
        self.base_url = base if base in BASE_URLS else DEFAULT_BASE_URL
        self.http = session or requests.Session()
        self.sleep = sleep or time.sleep
        self.now = now or time.time

    # ---------- transport ----------

    def _post(self, path: str, body: dict, timeout: float) -> dict:
        """One request. Raises MaxAEOError (definite answer) or UnknownOutcome."""
        if not self.api_key:
            raise MaxAEOError(1030, "The MaxAEO API key is missing.")
        try:
            resp = self.http.post(
                self.base_url + path,
                data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "User-Agent": USER_AGENT,
                },
                timeout=(10, timeout),
            )
        except requests.RequestException as exc:
            raise UnknownOutcome(f"Could not reach MaxAEO ({type(exc).__name__}).") from None

        status = resp.status_code
        if status in (404, 405):
            raise MaxAEOError(0, f"MaxAEO returned HTTP {status}. The request did not run.", http_status=status)
        if status == 401:
            raise MaxAEOError(1030, "", http_status=status)
        if status != 200:
            raise UnknownOutcome(f"MaxAEO returned HTTP {status}.")
        try:
            data = json.loads(resp.content.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise UnknownOutcome("MaxAEO returned a response that is not JSON.") from None
        if not isinstance(data, dict):
            raise UnknownOutcome("MaxAEO returned an unexpected response.")
        ret = data.get("ret")
        if ret == 1:
            ent = (data.get("data") or {}).get("ent")
            return ent if isinstance(ent, dict) else {}
        if ret == -1:
            raise UnknownOutcome(bilingual(data.get("msg")) or "MaxAEO is temporarily unavailable.")
        raise MaxAEOError.from_response(ret, data.get("msg"))

    def read(self, path: str, body: dict, retries: int = 3) -> dict:
        """Free read endpoints are safe to retry."""
        for attempt in range(retries + 1):
            try:
                return self._post(path, body, READ_TIMEOUT)
            except UnknownOutcome as exc:
                if attempt == retries:
                    raise MaxAEOError(0, f"{exc} Please try again later.") from None
            except MaxAEOError as exc:
                if exc.ret not in BUSY or attempt == retries:
                    raise
            self.sleep(2 ** (attempt + 1))
        raise MaxAEOError(0, "unreachable")

    # ---------- endpoints ----------

    def list_platforms(self) -> list[dict]:
        ent = self.read("/platforms/get", {})
        return [it for it in (ent.get("items") or []) if isinstance(it, dict)]

    def get_task(self, task_id: str, retries: int = 3) -> dict:
        return self.read("/task/get", {"task_id": task_id}, retries=retries)

    def find_submitted(self, platform: str, query: str, since: int) -> dict | None:
        ent = self.read(
            "/task/key/list",
            {"platform": platform, "keyword": query[:256], "start_time": since, "page_size": 5},
        )
        for item in ent.get("items") or []:
            if isinstance(item, dict) and (item.get("query") or "").strip() == query and item.get("task_id"):
                return item
        return None

    def submit(
        self,
        platform: str,
        query: str,
        *,
        wait_seconds: int = 0,
        deadline: float | None = None,
        busy_retries: int = 3,
    ) -> dict:
        """Submit one task without double billing.

        - 1024/1025 (busy): no task was created, back off and retry a few times.
        - Unknown outcome: look it up with /task/key/list. Found: use it. Not found: submit
          again, at most once in total.
        """
        query = query.strip()
        body: dict[str, Any] = {"platform": platform, "query": query, "priority": 2}
        wait_seconds = max(0, min(MAX_SERVER_WAIT, int(wait_seconds)))
        if wait_seconds:
            body["wait_seconds"] = wait_seconds
        since = int(self.now()) - 60  # clock skew margin
        resubmitted = False
        busy = 0
        while True:
            try:
                return self._post("/task/submit", body, wait_seconds + 30)
            except MaxAEOError as exc:
                if exc.ret not in BUSY or busy >= busy_retries:
                    raise
                delay = 15 * (2 ** busy)
                busy += 1
                if deadline is not None and self.now() + delay > deadline:
                    raise
                self.sleep(delay)
                continue
            except UnknownOutcome as exc:
                unknown = exc
            try:
                found = self.find_submitted(platform, query, since)
            except MaxAEOError:
                raise MaxAEOError(
                    0,
                    f"{unknown} The task may have been created. To avoid paying twice it was not "
                    "submitted again. Check your task list in the MaxAEO console before retrying.",
                ) from None
            if found:
                try:
                    return self.get_task(found["task_id"])
                except MaxAEOError:
                    return found
            if resubmitted:
                raise MaxAEOError(0, f"{unknown} The question was not submitted. Please try again later.")
            resubmitted = True

    def wait(self, task: dict, deadline: float) -> dict:
        """Poll /task/get about every 15 seconds until done or the deadline passes."""
        while task.get("status") not in TERMINAL:
            remaining = deadline - self.now()
            if remaining <= 0:
                break
            self.sleep(min(POLL_INTERVAL, remaining))
            try:
                task = self.get_task(task["task_id"], retries=0)
            except MaxAEOError as exc:
                if exc.ret in (1030, 1031):
                    raise
                # Temporary read problem; keep the last known state and try again.
        return task
