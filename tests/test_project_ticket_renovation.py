import traceback

import pytest

from interface import common, project


class _JsonResponse:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class _FakeRequest:
    def __init__(self, payload):
        self.headers = {
            "origin": "https://show.bilibili.com",
            "referer": "https://show.bilibili.com/",
        }
        self.payload = payload
        self.post_calls = []

    def post(self, *, url, data, isJson):
        self.post_calls.append((url, data, isJson, dict(self.headers)))
        return _JsonResponse(self.payload)

    def get(self, url):
        assert "linkgoods/list" in url
        return _JsonResponse({"data": {"list": []}})


def _ticket_renovation_payload():
    return {
        "code": 0,
        "success": True,
        "data": {
            "projectId": 1003217,
            "projectName": "新版票务活动",
            "hotProject": True,
            "endTime": 1760000000000,
            "salesDates": [{"dateStr": "2026-10-09", "week": "周五"}],
            "skuVenueInfo": {
                "venueName": "测试场馆",
                "addressDetail": "测试路 1 号",
            },
            "screenList": [
                {
                    "screenId": 345,
                    "screenName": "2026-10-09 19:00",
                    "startTime": 1760000000000,
                    "expressFee": 0,
                    "ticketList": [
                        {
                            "skuId": 456,
                            "skuName": "VIP 票",
                            "price": 12800,
                            "saleStart": "2026-08-01 12:00:00",
                            "saleFlagNumber": 101,
                            "canClick": False,
                        }
                    ],
                }
            ],
        },
    }


def test_ticket_renovation_link_extracts_project_id():
    assert (
        common._extract_project_id(
            "https://mall.bilibili.com/neul-next/ticket-renovation/detail.html"
            "?bilibiliappTest=&id=1003217"
        )
        == 1003217
    )


def test_new_ticket_renovation_payload_normalizes_camel_case_ticket_fields():
    request = _FakeRequest(_ticket_renovation_payload())

    payload = project._fetch_project_payload_new(
        request=request,
        project_id=1003217,
    )

    assert request.headers == {
        "origin": "https://show.bilibili.com",
        "referer": "https://show.bilibili.com/",
    }
    assert request.post_calls == [
        (
            project.NEW_PROJECT_DETAIL_URL,
            {"itemsId": 1003217, "itemsDetailPageType": 3},
            True,
            {
                "origin": "https://mall.bilibili.com",
                "referer": (
                    "https://mall.bilibili.com/neul-next/ticket-renovation/detail.html"
                    "?bilibiliappTest=&id=1003217"
                ),
            },
        )
    ]
    assert payload["name"] == "新版票务活动"
    assert payload["sales_dates"] == [
        {"dateStr": "2026-10-09", "week": "周五", "date": "2026-10-09"}
    ]
    assert payload["venue_info"] == {
        "venueName": "测试场馆",
        "addressDetail": "测试路 1 号",
        "name": "测试场馆",
        "address_detail": "测试路 1 号",
    }
    assert payload["start_time"] == 1760000000
    assert payload["end_time"] == 1760000000
    assert payload["screen_list"] == [
        {
            "screenId": 345,
            "screenName": "2026-10-09 19:00",
            "startTime": 1760000000000,
            "expressFee": 0,
            "ticketList": [
                {
                    "skuId": 456,
                    "skuName": "VIP 票",
                    "price": 12800,
                    "saleStart": "2026-08-01 12:00:00",
                    "saleFlagNumber": 101,
                    "canClick": False,
                }
            ],
            "id": 345,
            "name": "2026-10-09 19:00",
            "project_id": 1003217,
            "express_fee": 0,
            "start_time": 1760000000,
            "start_time_str": "",
            "ticket_list": [
                {
                    "skuId": 456,
                    "skuName": "VIP 票",
                    "price": 12800,
                    "saleStart": "2026-08-01 12:00:00",
                    "saleFlagNumber": 101,
                    "canClick": False,
                    "id": 456,
                    "desc": "VIP 票",
                    "sale_start": "2026-08-01 12:00:00",
                    "project_id": 1003217,
                    "screen_id": 345,
                    "screen_name": "2026-10-09 19:00",
                    "sale_flag_number": 101,
                    "clickable": False,
                }
            ],
        }
    ]


def test_new_ticket_renovation_ticket_list_produces_order_option():
    request = _FakeRequest(_ticket_renovation_payload())
    payload = project._fetch_project_payload_new(
        request=request,
        project_id=1003217,
    )

    options = project._fetch_ticket_options(
        request=request,
        project_payload=payload,
        selected_date=None,
    )

    assert len(options) == 1
    option = options[0]
    assert option["id"] == 456
    assert option["project_id"] == 1003217
    assert option["screen_id"] == 345
    assert option["price"] == 12800
    assert option["sale_status"] == "未开始"
    assert option["display"] == (
        "2026-10-09 19:00 - VIP 票 - ￥128.0 - 未开始 - "
        "【起售时间：2026-08-01 12:00:00】"
    )


class _DetailRequest(_FakeRequest):
    def __init__(self, new_response, old_response=None):
        super().__init__(new_response)
        self.old_response = old_response
        self.old_calls = 0

    def get(self, url):
        assert url.startswith(project.OLD_PROJECT_DETAIL_URL)
        self.old_calls += 1
        if isinstance(self.old_response, Exception):
            raise self.old_response
        return _JsonResponse(self.old_response)


def test_project_detail_diagnostics_are_opt_in_and_do_not_query_unused_api(monkeypatch):
    request = _DetailRequest(_ticket_renovation_payload())
    monkeypatch.setattr(project, "_make_request", lambda **kwargs: request)
    regular = project.fetch_project_detail(1003217)
    diagnosed = project.fetch_project_detail(1003217, include_diagnostics=True)
    assert diagnosed.pop("diagnostics") == {
        "source": "new",
        "attempts": {"new": "ok", "old": "not_attempted"},
    }
    assert regular == diagnosed
    assert "diagnostics" not in regular
    assert len(request.post_calls) == 2 and request.old_calls == 0


@pytest.mark.parametrize(
    "field,value",
    [("projectId", 9999), ("projectName", None), ("screenList", [None])],
)
def test_invalid_new_project_reports_old_fallback(field, value, caplog):
    new = _ticket_renovation_payload()
    new["data"][field] = value
    old = {"id": 1003217, "name": "旧活动", "screen_list": []}
    request = _DetailRequest(new, {"errno": 0, "data": old})
    result = project.fetch_project_payload(request, 1003217, include_diagnostics=True)
    assert result.pop("diagnostics") == {
        "source": "old",
        "attempts": {"new": "invalid_response", "old": "ok"},
    }
    assert old == result
    assert "已回退至旧接口" in caplog.text and "invalid_response" in caplog.text
    assert len(request.post_calls) == request.old_calls == 1


@pytest.mark.parametrize(
    "old,reason",
    [
        ({"errno": 0, "data": {}}, "invalid_response"),
        ({"errno": 0, "data": {"id": 1003217, "name": "旧活动"}}, "invalid_response"),
        (OSError("secret-in-query-string"), "request_error"),
    ],
)
def test_both_detail_apis_failed_without_exposing_request_or_response(old, reason):
    new = {"code": -1, "message": "secret-in-response"}
    request = _DetailRequest(new, old)
    with pytest.raises(project.ProjectDetailError) as error:
        project.fetch_project_payload(request, 1003217)
    assert error.value.diagnostics == {
        "source": None,
        "attempts": {"new": "api_error", "old": reason},
    }
    assert "secret-in" not in "".join(traceback.format_exception(error.value))
    assert len(request.post_calls) == request.old_calls == 1


@pytest.mark.parametrize(
    "status,reason",
    [
        ({}, "invalid_response"),
        ({"code": False}, "invalid_response"),
        ({"success": False}, "api_error"),
    ],
)
def test_new_detail_requires_valid_business_status(status, reason):
    body = {"data": _ticket_renovation_payload()["data"], **status}
    request = _DetailRequest(body, {"errno": False, "data": {}})
    with pytest.raises(project.ProjectDetailError) as error:
        project.fetch_project_payload(request, 1003217)
    assert error.value.diagnostics["attempts"] == {
        "new": reason,
        "old": "invalid_response",
    }
