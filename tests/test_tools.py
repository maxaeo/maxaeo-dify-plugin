import pytest
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from conftest import err, ok, platform_item, run_tool, task
from provider.maxaeo import MaxAEOProvider
from tools.ask_ai_platform import AskAIPlatformTool
from tools.check_brand_visibility import CheckBrandVisibilityTool
from tools.get_task_result import GetTaskResultTool
from tools.list_platforms import ListPlatformsTool
from tools.results import mentions

REFS = [
    {"rank": 1, "title": "Guide", "url": "https://www.example.com/guide", "domain": "example.com", "cited": True},
    {"rank": 2, "title": "Internal", "url": "doc_123", "source": "kb", "cited": False},
    {"rank": 3, "title": "Blog", "url": "https://blog.other.org/x"},
]


def done_task(**kw):
    return task(answer="Try **Acme** for this.", share_link="https://share.example/1", raw_result={"references": REFS}, **kw)


# ---------- ask_ai_platform ----------


def test_ask_success_returns_answer_sources_and_json(http, clock):
    http.on("/task/submit", ok(done_task()))
    text, data = run_tool(AskAIPlatformTool, {"question": "best tool?", "platform": "doubao"})
    assert "Try **Acme**" in text
    assert "[Guide](https://www.example.com/guide) (cited)" in text
    assert "Share link: https://share.example/1" in text
    assert data["ok"] and data["done"] and data["status"] == "succeeded"
    assert data["task_id"] == "task_1" and data["credits"] == 3
    assert [r["cited"] for r in data["references"]] == [True, False, None]
    assert data["references"][1]["url"] == ""  # non-http URL dropped
    assert data["references"][2]["domain"] == "blog.other.org"
    body = http.calls[0][1]
    assert body["wait_seconds"] == 120 and body["priority"] == 2


def test_ask_polls_until_done(http, clock):
    http.on("/task/submit", ok(task(status="running", answer="")))
    http.on("/task/get", ok(task(status="running")), ok(done_task()))
    text, data = run_tool(AskAIPlatformTool, {"question": "q", "platform": "chatgpt", "max_wait_seconds": 240})
    assert data["status"] == "succeeded"
    assert http.count("/task/submit") == 1


def test_ask_not_done_in_time_returns_task_id(http, clock):
    http.on("/task/submit", ok(task(task_id="task_slow", status="running")))
    http.on("/task/get", ok(task(task_id="task_slow", status="running")))
    text, data = run_tool(AskAIPlatformTool, {"question": "q", "platform": "gemini", "max_wait_seconds": 60})
    assert data["done"] is False and data["task_id"] == "task_slow"
    assert "get_task_result" in text and "task_slow" in text
    assert data["answer"] == ""


def test_ask_without_wait_returns_immediately(http, clock):
    http.on("/task/submit", ok(task(status="queued")))
    text, data = run_tool(AskAIPlatformTool, {"question": "q", "platform": "doubao", "wait": False})
    assert data["status"] == "queued"
    assert "wait_seconds" not in http.calls[0][1]
    assert http.count("/task/get") == 0


def test_ask_failed_task_reports_reason(http, clock):
    http.on(
        "/task/submit",
        ok(task(status="failed", credits=0, error_code="crawl_failed", error_message='{"zh":"抓取失败","en":"crawl failed"}')),
    )
    text, data = run_tool(AskAIPlatformTool, {"question": "q", "platform": "doubao"})
    assert data["error_code"] == "crawl_failed"
    assert "crawl failed" in text and "No credits were used" in text


def test_ask_insufficient_credits(http, clock):
    http.on("/task/submit", err(1023, en="insufficient credits"))
    text, data = run_tool(AskAIPlatformTool, {"question": "q", "platform": "doubao"})
    assert data["ok"] is False and data["error_code"] == 1023
    assert "https://maxaeo.ai/developers/pricing" in text


def test_ask_maintenance(http, clock):
    http.on("/task/submit", err(1029, en="platform under maintenance"))
    text, data = run_tool(AskAIPlatformTool, {"question": "q", "platform": "claude"})
    assert data["error_code"] == 1029 and "list_platforms" in text


def test_ask_rejects_empty_and_long_questions(http, clock):
    _, data = run_tool(AskAIPlatformTool, {"question": "  ", "platform": "doubao"})
    assert data["ok"] is False
    _, data = run_tool(AskAIPlatformTool, {"question": "x" * 4097, "platform": "doubao"})
    assert data["ok"] is False
    assert http.calls == []


def test_ask_uses_cn_region(http, clock):
    http.on("/task/submit", ok(done_task()))
    calls = []
    original = http.post

    def spy(url, **kw):
        calls.append(url)
        return original(url, **kw)

    http.post = spy
    run_tool(
        AskAIPlatformTool,
        {"question": "q", "platform": "doubao"},
        {"api_key": "gdev_test", "base_url": "https://maxaeo.cn/geoapi/geodata/developer"},
    )
    assert calls[0].startswith("https://maxaeo.cn/geoapi/geodata/developer/task/submit")


# ---------- get_task_result ----------


def test_get_task_result(http, clock):
    http.on("/task/get", ok(done_task()))
    text, data = run_tool(GetTaskResultTool, {"task_id": "task_1"})
    assert data["answer"].startswith("Try") and "Sources:" in text
    assert http.calls == [("/task/get", {"task_id": "task_1"})]


def test_get_task_result_validates_id(http, clock):
    _, data = run_tool(GetTaskResultTool, {"task_id": "abc"})
    assert data["ok"] is False and http.calls == []


def test_get_task_result_not_found(http, clock):
    http.on("/task/get", err(1031, en="task not found"))
    text, data = run_tool(GetTaskResultTool, {"task_id": "task_missing"})
    assert data["error_code"] == 1031 and data["task_id"] == "task_missing"


# ---------- list_platforms ----------


def test_list_platforms(http, clock):
    http.on(
        "/platforms/get",
        ok({"items": [platform_item("doubao", rate=0.98), platform_item("grok", has_stats=False, region="overseas")]}),
    )
    text, data = run_tool(ListPlatformsTool, {})
    rows = {r["platform"]: r for r in data["platforms"]}
    assert rows["doubao"]["p2_credits"] == 3 and rows["doubao"]["success_rate_24h"] == 0.98
    assert rows["grok"]["success_rate_24h"] is None
    assert "no data" in text and "| Doubao | doubao |" in text


# ---------- check_brand_visibility ----------

CATALOG = ok(
    {
        "items": [
            platform_item("doubao"),
            platform_item("deepseek"),
            platform_item("chatgpt", region="overseas"),
            platform_item("perplexity", region="overseas"),
            platform_item("claude", status="maintenance", p2=5),
            platform_item("kimi", p2=20),
            platform_item("qianwen"),
            platform_item("yuanbao"),
            platform_item("gemini"),
            platform_item("grok"),
        ]
    }
)


def answers(body):
    p = body["platform"]
    text = {
        "doubao": "We recommend Acme and others.",
        "deepseek": "Popular choices: Foo, Bar.",
        "chatgpt": "ACME Cloud is good.",
        "perplexity": "Maximum value tools.",
    }.get(p, "nothing")
    refs = [{"rank": 1, "url": "https://docs.acme.io/a", "cited": p != "doubao"}] if p in ("doubao", "chatgpt") else []
    return ok(task(task_id=f"task_{p}", platform=p, query=body["query"], answer=text, raw_result={"references": refs}))


def test_brand_check_end_to_end(http, clock):
    http.on("/platforms/get", CATALOG)
    http.handler("/task/submit", answers)
    text, data = run_tool(
        CheckBrandVisibilityTool,
        {
            "brand": "Acme",
            "aliases": "Acme Cloud, 艾克美",
            "domain": "https://www.acme.io/",
            "question": "best cloud?",
            "platforms": "doubao,deepseek,chatgpt,perplexity",
        },
    )
    rows = {r["platform"]: r for r in data["platforms"]}
    assert data["estimated_cost_credits"] == 12
    assert data["domain"] == "acme.io"
    assert rows["doubao"]["mentioned"] is True and rows["doubao"]["domain_cited"] is False
    assert rows["chatgpt"]["mentioned"] is True and rows["chatgpt"]["domain_cited"] is True
    assert rows["chatgpt"]["domain_urls"] == ["https://docs.acme.io/a"]
    assert rows["deepseek"]["mentioned"] is False
    assert rows["perplexity"]["mentioned"] is False  # "Maximum" is not "Max"/"Acme"
    assert "Mentioned in 2 of 4 answers." in text
    assert "Estimated cost: 12 credits" in text
    assert http.count("/task/submit") == 4


def test_brand_check_refuses_more_than_8_platforms(http, clock):
    plats = "doubao,deepseek,chatgpt,perplexity,kimi,qianwen,yuanbao,gemini,grok"
    text, data = run_tool(CheckBrandVisibilityTool, {"brand": "Acme", "question": "q", "platforms": plats})
    assert data["ok"] is False and "up to 8" in text
    assert http.calls == []


def test_brand_check_unknown_platform_submits_nothing(http, clock):
    http.on("/platforms/get", CATALOG)
    text, data = run_tool(CheckBrandVisibilityTool, {"brand": "Acme", "question": "q", "platforms": "doubao,nope"})
    assert data["ok"] is False and "nope" in text
    assert http.count("/task/submit") == 0


def test_brand_check_skips_maintenance_and_prices_the_rest(http, clock):
    http.on("/platforms/get", CATALOG)
    http.handler("/task/submit", answers)
    _, data = run_tool(CheckBrandVisibilityTool, {"brand": "Acme", "question": "q", "platforms": "claude, kimi，doubao"})
    assert [s["platform"] for s in data["skipped"]] == ["claude"]
    assert data["estimated_cost_credits"] == 23
    assert [r["platform"] for r in data["platforms"]] == ["kimi", "doubao"]


def test_brand_check_concurrency_is_bounded(http, clock):
    http.on("/platforms/get", CATALOG)
    http.handler("/task/submit", answers)
    http.delay = 0.05
    plats = "doubao,deepseek,chatgpt,perplexity,kimi,qianwen,yuanbao,gemini"
    _, data = run_tool(CheckBrandVisibilityTool, {"brand": "Acme", "question": "q", "platforms": plats})
    assert len(data["platforms"]) == 8
    assert 1 < http.max_in_flight <= 5


def test_brand_check_pending_and_failed_rows(http, clock):
    http.on("/platforms/get", CATALOG)

    def submit(body):
        if body["platform"] == "doubao":
            return err(1023, en="insufficient credits")
        return ok(task(task_id="task_slow", platform=body["platform"], status="running"))

    http.handler("/task/submit", submit)
    http.on("/task/get", ok(task(task_id="task_slow", platform="chatgpt", status="running")))
    text, data = run_tool(
        CheckBrandVisibilityTool,
        {"brand": "Acme", "question": "q", "platforms": "doubao,chatgpt", "max_wait_seconds": 30},
    )
    rows = {r["platform"]: r for r in data["platforms"]}
    assert rows["doubao"]["status"] == "not_submitted" and "pricing" in rows["doubao"]["error"]
    assert rows["chatgpt"]["status"] == "running" and rows["chatgpt"]["mentioned"] is None
    assert "task_slow" in text
    assert data["credits_used"] == 0


def test_mentions_matching():
    assert mentions("I like Acme.", ["acme"])
    assert not mentions("Maximum", ["Max"])
    assert mentions("推荐工具：艾克美", ["艾克美"])
    assert not mentions("anything", ["", " "])


# ---------- provider ----------


def test_provider_validates_with_free_call(http, clock):
    http.on("/platforms/get", ok({"items": []}))
    MaxAEOProvider().validate_credentials({"api_key": "gdev_test"})
    assert http.calls == [("/platforms/get", {})]


def test_provider_rejects_bad_key(http, clock):
    http.on("/platforms/get", err(1030, en="invalid key"))
    with pytest.raises(ToolProviderCredentialValidationError):
        MaxAEOProvider().validate_credentials({"api_key": "gdev_bad"})


def test_provider_requires_key(http, clock):
    with pytest.raises(ToolProviderCredentialValidationError):
        MaxAEOProvider().validate_credentials({"api_key": ""})


def test_brand_check_default_platforms(http, clock):
    http.on("/platforms/get", CATALOG)
    http.handler("/task/submit", answers)
    _, data = run_tool(CheckBrandVisibilityTool, {"brand": "Acme", "question": "best cloud?"})
    assert [r["platform"] for r in data["platforms"]] == ["chatgpt", "perplexity"]
