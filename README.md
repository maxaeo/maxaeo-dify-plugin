# MaxAEO AI Visibility

Ask real AI platforms a question from your Dify app and get the actual answer, the sources the platform used, and a share link. Check whether your brand is mentioned and whether your website is cited.

Supported platforms include ChatGPT, Perplexity, Gemini, Claude, Copilot, Grok, Google AI Mode, Google AI Overviews, Doubao, DeepSeek, Kimi, Tencent Yuanbao, Qwen, ERNIE Bot and more. Run **List Platforms** for the current list.

## Tools

| Tool | What it does | Cost |
| --- | --- | --- |
| Ask AI Platform | Asks one platform one question. Returns the answer in Markdown, the sources (with a cited flag), the share link, and the task ID. | Credits on success |
| Get Task Result | Fetches a task by its task ID. Use it when an answer was not ready yet. | Free |
| Check Brand Visibility | Asks the same question on up to 8 platforms. For each platform: is the brand mentioned, is your domain cited, share link. Adds a short Markdown summary and the estimated cost. | Credits on success, per platform |
| List Platforms | Platform IDs, region, status, price in credits, and 24-hour success rate. | Free |

Each tool returns a `text` output (readable summary) and a `json` output (structured fields for later workflow nodes).

## Setup

1. Sign in to the [MaxAEO developer console](https://maxaeo.ai/developers/?utm_source=dify&utm_medium=plugin&utm_campaign=maxaeo) and create an API key. Keys start with `gdev_`.
2. New accounts get 100 free credits. A standard run costs 3 credits on most platforms (some platforms cost more; see List Platforms). Only successful tasks are billed. Top up at [maxaeo.ai/developers/pricing](https://maxaeo.ai/developers/pricing).
3. In Dify, install the plugin, open **MaxAEO AI Visibility**, and paste the API key.
4. Optional: set **API region** to China mainland if your Dify server is in mainland China. Both regions accept the same key.

Saving the credential calls the free platform list endpoint, so a wrong key is reported right away.

## Usage

### In an Agent

Add the tools and ask, for example:

> Ask Perplexity "which CRM fits a 10-person sales team" and tell me which sources it cites.

> Check whether Acme shows up when people ask ChatGPT and Perplexity "which project management tool is good for small teams". Our site is acme.com.

### In a Workflow

Ask AI Platform inputs:

```text
question: which CRM fits a 10-person sales team
platform: perplexity
wait: true
max_wait_seconds: 240
```

JSON output (shortened):

```json
{
  "ok": true,
  "task_id": "task_...",
  "platform": "perplexity",
  "status": "succeeded",
  "done": true,
  "answer": "...",
  "references": [{"rank": 1, "title": "...", "url": "https://...", "domain": "...", "cited": true}],
  "share_link": "https://...",
  "credits": 3
}
```

`cited` is `true` (cited in the answer), `false` (found but not cited), or `null` (the platform does not say).

### Waiting for answers

How long an answer takes depends on the platform and the queue. The tools wait up to **Max wait (seconds)** (default 240, max 300). If a task is not done by then, the output has `"done": false` and the `task_id`. Pass that ID to **Get Task Result** later. Do not ask the same question again: every new question is a new paid task.

### Check Brand Visibility inputs

- `brand` (required) and `aliases` (optional, comma separated)
- `domain` (optional), for example `acme.com`; subdomains count
- `question` (required); leave the brand name out of it to see whether the AI recommends the brand on its own
- `platforms`: comma separated IDs, default `doubao,deepseek,chatgpt,perplexity`, up to 8

The tool reads current prices first and reports `estimated_cost_credits` (sum of standard prices). Platforms in maintenance are skipped and not billed. Up to 5 platforms are asked at the same time.

## Connection requirements

The plugin sends HTTPS POST requests to one endpoint, chosen by the API region setting:

- International: `https://maxaeo.ai/geoapi/geodata/developer`
- China mainland: `https://maxaeo.cn/geoapi/geodata/developer`

The API key is sent only in the `Authorization: Bearer` header to that endpoint. No other hosts are contacted. All requests have timeouts.

## Errors

Errors come back as text plus `{"ok": false, "error_code": ..., "error": "..."}`. Common codes: `1023` not enough credits, `1030` invalid key, `1029` platform under maintenance, `1031` task not found. If a submission times out, the plugin looks the task up before trying again and submits again at most once, so a dropped connection does not bill you twice.

## Privacy

The plugin sends your question and the selected platform to the MaxAEO API. See [PRIVACY.md](PRIVACY.md).

## Source and contact

- Source: https://github.com/maxaeo/maxaeo-dify-plugin
- API documentation: https://maxaeo.ai/docs/developers/
- Contact: support@maxaeo.ai
