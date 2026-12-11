"""Check exactly one public project-detail API without reading account credentials."""

import argparse
import json

import requests

from . import project


class _PublicRequest:
    def __init__(self, session):
        self.session = session
        self.headers = {"User-Agent": "biliTickerBuy/read-only-check"}
        self.status = None

    def _request(self, method, url, **kwargs):
        response = self.session.request(
            method,
            url,
            headers=self.headers,
            # Keep normal proxy/CA settings but disable implicit .netrc authentication.
            auth=lambda prepared: prepared,
            timeout=(5, 10),
            allow_redirects=False,
            **kwargs,
        )
        self.status = response.status_code
        if not 200 <= self.status < 300:
            raise requests.HTTPError(response=response)
        return response

    def post(self, *, url, data, isJson):
        if url != project.NEW_PROJECT_DETAIL_URL or not isJson:
            raise ValueError("unexpected public detail POST")
        return self._request("POST", url, json=data)

    def get(self, url):
        if not url.startswith(project.OLD_PROJECT_DETAIL_URL + "?"):
            raise ValueError("unexpected public detail GET")
        return self._request("GET", url)


def check_project(project_id: int, api: str):
    fetch = {
        "new": project._fetch_project_payload_new,
        "old": project._fetch_project_payload_old,
    }[api]
    report = {"project_id": project_id, "api": api}
    with requests.Session() as session:
        request = _PublicRequest(session)
        try:
            payload = fetch(request=request, project_id=project_id)
        except requests.HTTPError:
            status = request.status
            if status in (401, 403):
                outcome = "access_denied"
            elif status == 429:
                outcome = "rate_limited"
            else:
                outcome = "http_error"
        except requests.Timeout:
            outcome = "timeout"
        except (requests.RequestException, ValueError, project._ProjectAPIError) as exc:
            outcome = project._attempt_error(exc)
        else:
            outcome = "ok"
            report.update(name=payload["name"], screens=len(payload["screen_list"]))
    return {**report, "http_status": request.status, "outcome": outcome}


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="匿名检查一个活动的公开详情，每次仅请求一个接口。"
    )
    parser.add_argument("project_id", type=int, help="官方活动页中的数字 ID")
    parser.add_argument(
        "--api",
        choices=("new", "old"),
        default="new",
        help="要验证的详情接口，默认 new",
    )
    args = parser.parse_args(argv)
    if args.project_id <= 0:
        parser.error("project_id 必须是正整数")
    report = check_project(args.project_id, args.api)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["outcome"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
