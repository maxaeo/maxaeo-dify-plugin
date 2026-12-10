import requests

from conftest import FakeResponse, err, ok, task
from tools import maxaeo_client as mc
from tools.maxaeo_client import MaxAEOClient, MaxAEOError


def make(http, clock, base=None):
    return MaxAEOClient("gdev_test", base)


def test_parses_json_body_with_text_plain_content_type(http, clock):
    http.on("/platforms/get", ok({"items": [{"platform": "doubao"}]}))
    assert make(http, clock).list_platforms() == [{"platform": "doubao"}]
    assert http.calls == [("/platforms/get", {})]


def test_base_url_allowlist(http, clock):
    assert make(http, clock, "https://maxaeo.cn/geoapi/geodata/developer/").base_url.endswith("maxaeo.cn/geoapi/geodata/developer")
    assert make(http, clock, "https://evil.example.com").base_url == mc.DEFAULT_BASE_URL
    assert make(http, clock, None).base_url == mc.DEFAULT_BASE_URL


def test_business_error_message_is_bilingual(http, clock):
    http.on("/task/get", err(1031, en="task not found", zh="任务不存在"))
    try:
        make(http, clock).get_task("task_x")
    except MaxAEOError as exc:
        assert exc.ret == 1031
        assert exc.message == "task not found (任务不存在)"
    else:
        raise AssertionError("expected error")


def test_msg_that_is_not_json_is_kept(http, clock):
    http.on("/task/get", FakeResponse({"ret": 1001, "msg": "plain text"}))
    try:
        make(http, clock).get_task("task_x")
    except MaxAEOError as exc:
        assert exc.ret == 1001 and exc.message == "plain text"


def test_http_401_maps_to_invalid_key(http, clock):
    http.on("/platforms/get", FakeResponse(status=401, raw=b"unauthorized"))
    try:
        make(http, clock).list_platforms()
    except MaxAEOError as exc:
        assert exc.ret == 1030
        assert "invalid" in mc.explain(exc)


def test_read_retries_on_temporary_errors(http, clock):
    http.on("/platforms/get", FakeResponse(status=502, raw=b""), err(-1), ok({"items": []}))
    assert make(http, clock).list_platforms() == []
    assert http.count("/platforms/get") == 3
    assert clock.sleeps == [2, 4]


def test_insufficient_credits_explained_with_top_up_link(http, clock):
    http.on("/task/submit", err(1023, en="insufficient credits"))
    client = make(http, clock)
    try:
        client.submit("doubao", "q")
    except MaxAEOError as exc:
        assert exc.ret == 1023
        assert "https://maxaeo.ai/developers/pricing" in mc.explain(exc, client.base_url)
    assert http.count("/task/submit") == 1  # never retried


def test_cn_region_top_up_link(http, clock):
    client = make(http, clock, "https://maxaeo.cn/geoapi/geodata/developer")
    assert "https://maxaeo.cn/developers/pricing" in mc.explain(MaxAEOError(1023, ""), client.base_url)


def test_submit_body_has_only_documented_fields(http, clock):
    http.on("/task/submit", ok(task(status="queued")))
    make(http, clock).submit("doubao", "  hello  ", wait_seconds=500)
    path, body = http.calls[0]
    assert body == {"platform": "doubao", "query": "hello", "priority": 2, "wait_seconds": 120}


def test_submit_busy_backs_off_then_succeeds(http, clock):
    http.on("/task/submit", err(1024), err(1025), ok(task(status="queued")))
    t = make(http, clock).submit("doubao", "q")
    assert t["status"] == "queued"
    assert http.count("/task/submit") == 3
    assert clock.sleeps == [15, 30]
    assert http.count("/task/key/list") == 0  # busy means no task was created


def test_submit_unknown_outcome_recovers_existing_task(http, clock):
    http.on("/task/submit", requests.Timeout("slow"))
    http.on("/task/key/list", ok({"items": [{"task_id": "task_found", "query": "q", "status": "running"}]}))
    http.on("/task/get", ok(task("task_found", status="running")))
    t = make(http, clock).submit("doubao", "q")
    assert t["task_id"] == "task_found"
    assert http.count("/task/submit") == 1  # not billed twice
    _, lookup = [c for c in http.calls if c[0] == "/task/key/list"][0]
    assert lookup == {"platform": "doubao", "keyword": "q", "start_time": int(clock.t) - 60, "page_size": 5}


def test_submit_unknown_outcome_ignores_other_questions(http, clock):
    http.on("/task/submit", err(-1), ok(task("task_new", status="queued")))
    http.on("/task/key/list", ok({"items": [{"task_id": "task_other", "query": "q and more"}]}))
    t = make(http, clock).submit("doubao", "q")
    assert t["task_id"] == "task_new"
    assert http.count("/task/submit") == 2


def test_submit_resubmits_at_most_once(http, clock):
    http.on("/task/submit", FakeResponse(status=503, raw=b""))
    http.on("/task/key/list", ok({"items": []}))
    try:
        make(http, clock).submit("doubao", "q")
    except MaxAEOError as exc:
        assert exc.ret == 0
    else:
        raise AssertionError("expected error")
    assert http.count("/task/submit") == 2
    assert http.count("/task/key/list") == 2


def test_submit_does_not_resubmit_when_lookup_fails(http, clock):
    http.on("/task/submit", requests.ConnectionError("dropped"))
    http.on("/task/key/list", requests.ConnectionError("dropped"))
    try:
        make(http, clock).submit("doubao", "q")
    except MaxAEOError as exc:
        assert "not submitted again" in exc.message
    assert http.count("/task/submit") == 1


def test_submit_404_is_definite(http, clock):
    http.on("/task/submit", FakeResponse(status=404, raw=b""))
    try:
        make(http, clock).submit("doubao", "q")
    except MaxAEOError:
        pass
    assert http.count("/task/key/list") == 0


def test_wait_polls_until_done(http, clock):
    http.on("/task/get", ok(task(status="running")), ok(task(status="succeeded")))
    client = make(http, clock)
    t = client.wait(task(status="queued"), deadline=clock.now() + 240)
    assert t["status"] == "succeeded"
    assert clock.sleeps == [15, 15]


def test_wait_stops_at_deadline(http, clock):
    http.on("/task/get", ok(task(status="running")))
    client = make(http, clock)
    t = client.wait(task(status="queued"), deadline=clock.now() + 40)
    assert t["status"] == "running"
    assert sum(clock.sleeps) == 40
