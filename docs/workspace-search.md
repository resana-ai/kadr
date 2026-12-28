# Workspace search

Resana Core calls `kadr.search_records` from the organization search. A direct MCP client uses the local tool name `search_records` and the same organization and person as the product page. The caller needs `kadr.jobs:read`. The tool has read access only.

Search covers jobs visible to the hiring team member across all job statuses. The request takes a query of 2 to 80 characters and an optional limit of 1 to 20. Core requests six results. To retrieve three results through MCP, send this request to the authenticated MCP endpoint.

```json
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_records","arguments":{"q":"تهران","limit":3}}}
```

The response contains `total`, the count of visible matches, and `items`. Each item has `id`, `kind` (`job`), `title`, `note`, and an absolute `url` for `/jobs/{id}`. Core accepts links only on the configured product origin. Keep the product web origin and Core’s registered public URL in sync. A person following a link must still pass the page’s access checks.

An empty result means no visible records matched. If the product does not answer, check the product’s availability and access settings before interpreting the results. The [tool catalog](agent-actions.md) describes other available actions.

## Choosing a job for an authorized handoff

A partner service uses `GET /v1/transfers/jobs` with its own `kadr.transfers:write` grant and the authorized workspace in `X-Resana-Org`. The response includes only non-confidential open and paused jobs. Each item has an ID, title, city and status. A human access token cannot call this service endpoint.

Search by title with `q` up to 100 characters. For example, `GET /v1/transfers/jobs?q=Support&limit=20` returns the newest matches first. Equal creation times use descending job ID. The default limit is 100, and allowed values are 1 to 100. Send `next_cursor` as `cursor` on the next request, preserving the query and workspace. Stop at a null cursor and discard old cursors whenever filters change. Restart the search on an invalid cursor.

`POST /v1/transfers` rechecks the job, source and contacts. An unavailable confidential job returns 404. If two different people match the email and the phone, the service returns 409 with `KADR_CONTACT_CONFLICT`. Ask an authorized recruiter to review both profiles. A repeat for an existing application returns its ID with `duplicate=true`. Treat that as a successful receipt. To see the latest stage, call `GET /v1/transfers/status` with the application ID. The response is scoped to the sending product.

## انتخاب فرصت شغلی برای معرفی

سرویس معرفی‌کننده با مجوز `kadr.transfers:write` و شناسهٔ سازمان در `X-Resana-Org` فهرست فرصت‌های باز یا متوقف‌شده را می‌گیرد. آگهی‌های محرمانه نمایش داده نمی‌شوند. برای جست‌وجو در عنوان، تا ۱۰۰ نویسه در `q` بنویسید. نتایج از تازه‌ترین آگهی شروع می‌شوند. برای ادامه، مقدار `next_cursor` را در `cursor` بفرستید. با تغییر عبارت یا سازمان، جست‌وجو را از ابتدا شروع کنید.

اگر ایمیل و شمارهٔ همراه به دو پروندهٔ متفاوت برسند، ابتدا پرونده‌ها را در کادر بررسی کنید. پاسخ `duplicate=true` یعنی همان درخواست قبلی پیدا شده است. برای دیدن مرحلهٔ جاری از شناسهٔ همان درخواست استفاده کنید.
