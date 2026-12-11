import json

import pytest
import requests

from interface import search


def _mock_search(monkeypatch, payload, status=200):
    response = requests.Response()
    response.status_code = status
    response._content = (
        payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
    )
    monkeypatch.setattr(search, "get_login_state", lambda **_: {"logged_in": True})
    monkeypatch.setattr(search.requests, "get", lambda *_, **__: response)


@pytest.mark.parametrize("key", ["errno", "code"])
def test_search_preserves_valid_results(monkeypatch, key):
    tickets = [{"title": "示例活动", "price_low": 1200}]
    _mock_search(monkeypatch, {key: 0, "data": {"result": tickets, "total": 23}})
    result = search.search_tickets(" 示例 ", cookies=[])
    assert result["ok"] is True
    assert result["results"] == tickets
    assert result["total"] == 23
    assert result["keyword"] == "示例"


def test_search_accepts_empty_result_list(monkeypatch):
    _mock_search(monkeypatch, {"code": 0, "data": {"result": []}})
    result = search.search_tickets("示例", cookies=[])
    assert result["results"] == []
    assert result["total"] == 0
    assert "没有找到" in search.format_ticket_search_results_text(result)


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        (b"<html>Service unavailable</html>", "JSON"),
        ([], "JSON"),
        ({"data": {"result": []}}, "code"),
        ({"code": False, "data": {"result": []}}, "code"),
        ({"code": 0}, "data"),
        ({"code": 0, "data": []}, "data"),
        ({"code": 0, "data": {"items": []}}, "data.result"),
        ({"code": 0, "data": {"result": None}}, "data.result"),
        ({"code": 0, "data": {"result": {}}}, "data.result"),
        ({"code": 0, "data": {"result": "活动"}}, "data.result"),
        ({"code": 0, "data": {"result": [None]}}, "data.result"),
    ],
)
def test_search_rejects_incompatible_response(monkeypatch, payload, field):
    _mock_search(monkeypatch, payload)
    with pytest.raises(RuntimeError) as caught:
        search.search_tickets("示例", cookies=[])
    assert field in str(caught.value)


def test_search_preserves_business_error(monkeypatch):
    _mock_search(monkeypatch, {"errno": 1, "msg": "临时维护"})
    with pytest.raises(RuntimeError, match="临时维护"):
        search.search_tickets("示例", cookies=[])


def test_search_rejects_http_error_even_with_success_payload(monkeypatch):
    _mock_search(monkeypatch, {"code": 0, "data": {"result": []}}, status=503)
    with pytest.raises(requests.HTTPError):
        search.search_tickets("示例", cookies=[])


def test_search_requires_login_without_querying_search(monkeypatch):
    monkeypatch.setattr(search, "get_login_state", lambda **_: {"logged_in": False})
    monkeypatch.setattr(search.requests, "get", lambda *_, **__: pytest.fail())
    result = search.search_tickets("示例", cookies=[])
    assert result["ok"] is False
    assert result["requires_login"] is True
    assert result["next_action"] == "prompt_login"
