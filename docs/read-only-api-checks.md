# 检查会员购的只读接口

在官方活动页确认活动名称和场次，再取链接里 `id=` 后的数字。进入本仓库，按项目锁文件安装依赖。以下命令每次只访问指定活动的一条详情接口。检查工具不读取用户 Cookie 或 netrc 凭据，不跟随重定向，不重试，也不会进入购票流程。

```bash
uv sync --frozen
uv run --frozen python -m interface.check_project <活动ID> --api new
uv run --frozen python -m interface.check_project <活动ID> --api old
```

输出是一行 JSON。成功时退出码为 0，返回活动 ID、名称和场次数量，可与官方页面核对。在未改动环境中复测同一个活动，可以区分“新旧接口都能读”和“目前只有旧接口能读”。活动下架后应更换对照样本。

| outcome | 含义和处理方法 |
|---|---|
| `ok` | 指定接口返回的业务状态及详情格式通过检查。只覆盖该活动的元数据。 |
| `invalid_response` | 返回内容无法解析，或 ID、名称、场次等字段与预期不符。先对照官方页面，再检查字段变化。 |
| `api_error` | 服务返回业务失败。活动下架、项目类别或访问条件也可能导致失败。 |
| `access_denied` / `rate_limited` | 访问被拒绝或受到限流，应停止本轮线上检查。 |
| `http_error` / `timeout` / `request_error` | 查看 HTTP 状态和网络条件。遇到临时服务故障不能据此判断接口已经下线。 |

应用平时仍优先使用新详情接口。成功回退时会记录一条告警。程序调用方可以使用 `fetch_project_detail(..., include_diagnostics=True)` 读取 `diagnostics.source` 和 `diagnostics.attempts`。两条路径均失败时，`interface.project.ProjectDetailError.diagnostics` 保留各自的失败类别。单次检查命令不会触发这项自动回退。

## 更新和复测

搜索需要登录。离线用例分别覆盖未登录、空结果、字段缺失、业务失败和 HTTP 错误。线上检查命令只读取公开详情，无法验证登录搜索或交易流程。

发现响应格式变化时，保留脱敏后的最小样本，先加入一个能复现问题的测试，再调整 `interface/project.py` 或 `interface/search.py` 的解析。新增可选字段通常不影响现有功能，无需把整个响应锁死成必须完全相同的快照。

```bash
uv run --frozen python -m pytest -q tests/test_project_ticket_renovation.py tests/test_ticket_search_response.py tests/test_public_detail_check.py
```

## 本次验证记录

2026 年 12 月 11 日，对[中山·纸梦相逢的官方活动页](https://show.bilibili.com/platform/detail.html?id=1006832)所列项目匿名查询。新旧详情接口各调用一次，均返回 HTTP 200，解析出的项目 ID 为 `1006832`，场次数均为 1。此结果只覆盖当日这一个样本，登录搜索、库存、下单和支付均未做线上验证。

Windows、Python 3.11.16 和项目锁文件环境下，上述三个文件共 41 项离线测试通过。全套测试有 177 项通过、7 项失败。在相同环境对未改动的上游提交 `b77477c` 复测，139 项通过，失败的是同样 7 项，涉及配置默认值、请求与代理，以及 Windows 进程接口。
