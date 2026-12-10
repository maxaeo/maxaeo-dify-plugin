"""Test helpers: a fake HTTP session and a fake clock. No real network calls."""

import json
import os
import sys
import threading

import pytest
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import maxaeo_client as mc  # noqa: E402


class FakeResponse:
    def __init__(self, payload=None, status=200, raw=None):
        self.status_code = status
        if raw is not None:
            self.content = raw
        else:
            self.content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.headers = {"Content-Type": "text/plain; charset=utf-8"}


def ok(ent):
    return FakeResponse({"ret": 1, "data": {"ent": ent}})


def err(ret, en="error", zh="错误"):
    return FakeResponse({"ret": ret, "msg": json.dumps({"zh": zh, "en": en}, ensure_ascii=False)})


class FakeHTTP:
    """Routes POSTs by path. A route is a list of responses (popped in order) or a callable(body)."""

    def __init__(self):
        self.routes = {}
        self.calls = []
        self.lock = threading.Lock()
        self.in_flight = 0
        self.max_in_flight = 0
        self.delay = 0.0

    def on(self, path, *responses):
        self.routes.setdefault(path, []).extend(responses)
        return self

    def handler(self, path, fn):
        self.routes[path] = fn
        return self

    def count(self, path):
        return sum(1 for p, _ in self.calls if p == path)

    def post(self, url, data=None, headers=None, timeout=None):
        path = "/" + url.split("/developer/", 1)[1]
        body = json.loads(data.decode("utf-8"))
        assert headers["Authorization"].startswith("Bearer ")
        with self.lock:
            self.calls.append((path, body))
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            if self.delay:
                threading.Event().wait(self.delay)
            route = self.routes.get(path)
            if callable(route):
                result = route(body)
            else:
                with self.lock:
                    if not route:
                        raise AssertionError(f"unexpected call to {path}")
                    result = route.pop(0) if len(route) > 1 else route[0]
            if isinstance(result, Exception):
                raise result
            return result
        finally:
            with self.lock:
                self.in_flight -= 1


class FakeClock:
    def __init__(self, start=1_800_000_000.0):
        self.t = start
        self.sleeps = []
        self.lock = threading.Lock()

    def now(self):
        return self.t

    def sleep(self, seconds):
        with self.lock:
            self.sleeps.append(seconds)
            self.t += seconds


@pytest.fixture
def http(monkeypatch):
    fake = FakeHTTP()
    monkeypatch.setattr(mc.requests, "Session", lambda: fake)
    return fake


@pytest.fixture
def clock(monkeypatch):
    fake = FakeClock()
    monkeypatch.setattr(mc.time, "sleep", fake.sleep)
    monkeypatch.setattr(mc.time, "time", fake.now)
    return fake


def task(task_id="task_1", status="succeeded", platform="doubao", query="q", **extra):
    base = {
        "task_id": task_id,
        "platform": platform,
        "query": query,
        "status": status,
        "answer": "",
        "share_link": "",
        "error_code": "",
        "error_message": "",
        "credits": 3,
    }
    base.update(extra)
    return base


def platform_item(platform, status="normal", p2=3, has_stats=True, rate=0.9, region="domestic"):
    return {
        "platform": platform,
        "region": region,
        "platform_status": status,
        "p1_credits": p2 * 2,
        "p2_credits": p2,
        "has_stats": has_stats,
        "success_rate": rate if has_stats else 0,
    }


def run_tool(tool_cls, params, creds=None):
    tool = tool_cls.from_credentials(creds or {"api_key": "gdev_test", "base_url": mc.DEFAULT_BASE_URL})
    messages = list(tool.invoke(params))
    text = "".join(m.message.text for m in messages if m.type.value == "text")
    jsons = [m.message.json_object for m in messages if m.type.value == "json"]
    return text, jsons[0] if jsons else None


# Re-exported for tests
__all__ = ["FakeResponse", "ok", "err", "task", "platform_item", "run_tool", "requests"]
