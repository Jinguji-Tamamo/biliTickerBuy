import json

import pytest
import requests

from interface import check_project as probe


def _reply(monkeypatch, *, status=200, payload=None, error=None):
    calls = []

    def send(self, method, url, **kwargs):
        calls.append((method, url, kwargs))
        if error is not None:
            raise error
        response = requests.Response()
        response.status_code = status
        response._content = json.dumps(payload).encode()
        return response

    monkeypatch.setattr(requests.Session, "request", send)
    return calls


@pytest.mark.parametrize(
    ("api", "method", "payload"),
    [
        (
            "new",
            "POST",
            {
                "code": 0,
                "data": {
                    "projectId": 17,
                    "projectName": "样例",
                    "screenList": [{"screenId": 3, "ticketList": []}],
                },
            },
        ),
        (
            "old",
            "GET",
            {"errno": 0, "data": {"id": 17, "name": "样例", "screen_list": []}},
        ),
    ],
)
def test_single_read_uses_selected_detail_parser(
    monkeypatch, capsys, api, method, payload
):
    calls = _reply(monkeypatch, payload=payload)
    assert probe.main(["17", "--api", api]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report == {
        "project_id": 17,
        "api": api,
        "outcome": "ok",
        "http_status": 200,
        "name": "样例",
        "screens": int(api == "new"),
    }
    assert len(calls) == 1
    verb, _, options = calls[0]
    assert verb == method and not options["allow_redirects"]
    assert "cookie" not in {k.lower() for k in options["headers"]}
    # 明确指定不添加认证信息，requests 不会从用户的 netrc 读取凭据。
    prepared = requests.Request("GET", "https://example.org").prepare()
    assert "Authorization" not in options["auth"](prepared).headers


@pytest.mark.parametrize(
    ("status", "outcome"),
    [
        (302, "http_error"),
        (403, "access_denied"),
        (429, "rate_limited"),
        (503, "http_error"),
    ],
)
def test_probe_stops_on_http_status(monkeypatch, status, outcome):
    calls = _reply(monkeypatch, status=status)
    report = probe.check_project(17, "new")
    assert report["http_status"] == status and report["outcome"] == outcome
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("payload", "error", "outcome"),
    [
        ({"code": 0, "data": {}}, None, "invalid_response"),
        ({"code": 3, "message": "sensitive response"}, None, "api_error"),
        (None, requests.Timeout("sensitive request"), "timeout"),
        (None, requests.ConnectionError("sensitive request"), "request_error"),
    ],
)
def test_probe_reports_only_error_category(
    monkeypatch, capsys, payload, error, outcome
):
    calls = _reply(monkeypatch, payload=payload, error=error)
    assert probe.main(["17"]) == 1
    text = capsys.readouterr().out
    assert json.loads(text)["outcome"] == outcome
    assert "sensitive" not in text and len(calls) == 1


def test_bad_id_never_issues_request(monkeypatch):
    calls = _reply(monkeypatch)
    with pytest.raises(SystemExit) as exc:
        probe.main(["0"])
    assert exc.value.code == 2 and not calls
