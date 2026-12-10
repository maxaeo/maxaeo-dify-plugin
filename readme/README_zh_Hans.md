# MaxAEO AI 可见度

在 Dify 应用里向真实的 AI 平台提问，拿到平台的回答原文、引用来源和分享链接；也可以看品牌有没有被提到、网站有没有被引用。

支持豆包、腾讯元宝、千问、DeepSeek、Kimi、文心一言、智谱清言、讯飞星火、秘塔 AI 搜索、小红书点点，以及 ChatGPT、Perplexity、Gemini、Claude、Copilot、Grok、Google AI Mode、Google AI 概览。当前可用平台以「平台列表」工具的返回为准。

## 工具

| 工具 | 做什么 | 费用 |
| --- | --- | --- |
| 向 AI 平台提问 | 向一个平台问一个问题，返回回答原文（Markdown）、引用来源（带是否被正文引用的标记）、分享链接和任务 ID | 成功才扣点 |
| 获取任务结果 | 按任务 ID 查询结果，用于之前还没出结果的任务 | 免费 |
| 查品牌 AI 可见度 | 在最多 8 个平台问同一个问题，逐个平台给出：有没有提到品牌、有没有引用你的域名、分享链接，并附一段 Markdown 小结和预计扣点 | 每个平台成功才扣点 |
| 平台列表 | 平台 ID、地区、状态、点数单价、近 24 小时成功率 | 免费 |

每个工具都输出 `text`（可读的小结）和 `json`（给后续节点用的结构化字段）。

## 配置

1. 登录 [MaxAEO 开发者控制台](https://maxaeo.cn/developers/?utm_source=dify&utm_medium=plugin&utm_campaign=maxaeo)，创建 API Key（以 `gdev_` 开头）。
2. 新账号赠送 100 点。多数平台标准档每次 3 点（个别平台更贵，见「平台列表」），只有成功的任务扣点。充值入口：[maxaeo.cn/developers/pricing](https://maxaeo.cn/developers/pricing)。
3. 在 Dify 安装插件，打开「MaxAEO AI 可见度」，粘贴 API Key。
4. Dify 服务器在中国大陆时，把「API 地址」改成 `https://maxaeo.cn/geoapi/geodata/developer`；其他情况保持默认。两边用同一个 Key。

保存凭据时会调用一次免费的平台列表接口，Key 填错会马上提示。

## 使用

### 在 Agent 里

加上这些工具后直接说，例如：

> 去豆包问「小团队用什么项目管理工具好」，告诉我它引用了哪些来源。

> 看看用户在豆包和腾讯元宝上问「小团队用什么项目管理工具好」时，会不会提到 Acme。我们的网站是 acme.com。

### 等结果

出结果要多久取决于平台和排队情况。工具最多等待「最长等待秒数」（默认 240，最大 300）。到时还没出结果，输出里会有 `"done": false` 和 `task_id`，之后把这个 ID 交给「获取任务结果」即可。不要重新提问：每次新提问都会新建一个计费任务。

### 查品牌 AI 可见度的参数

- `brand` 品牌名（必填），`aliases` 别名（可选，逗号分隔）
- `domain` 网站域名（可选），例如 `acme.com`，子域名也算
- `question` 问题（必填）。问题里尽量不带品牌名，才能看出 AI 会不会主动推荐
- `platforms` 平台 ID，逗号分隔，默认 `chatgpt,perplexity`，最多 8 个；国内平台填 ID，例如 `doubao,yuanbao`

工具会先读取当前单价，在结果里给出 `estimated_cost_credits`（标准档单价之和）。维护中的平台会跳过，不扣点。最多同时向 5 个平台提问。

## 网络要求

插件只向一个地址发 HTTPS POST 请求，由「API 地址」决定（只接受下面两个，填别的会回到默认）：

- 国际：`https://maxaeo.ai/geoapi/geodata/developer`
- 中国大陆：`https://maxaeo.cn/geoapi/geodata/developer`

API Key 只放在发往该地址的 `Authorization: Bearer` 请求头里，不访问其他地址。

## 隐私

插件只把问题和所选平台发给 MaxAEO API，详见 [PRIVACY.md](../PRIVACY.md)。MaxAEO 国内站的隐私政策：https://maxaeo.cn/privacy-policy/

## 源码与联系方式

- 源码：https://github.com/maxaeo/maxaeo-dify-plugin
- API 文档：https://maxaeo.cn/docs/developers/
- 联系：support@maxaeo.ai
