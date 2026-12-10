# Privacy Policy

This plugin sends data to the MaxAEO API only when you run one of its tools or save its credentials.

## What is sent

- **Ask AI Platform**: the question text and the selected platform ID.
- **Check Brand Visibility**: the question text and the selected platform IDs. The brand name, aliases, and domain are not sent; they are only compared with the answers inside the plugin.
- **Get Task Result**: the task ID.
- **List Platforms** and saving credentials: an empty request.

MaxAEO then asks the selected AI platform (for example ChatGPT or Doubao) the question to produce the answer. No other data is sent. The plugin does not collect names, emails, phone numbers, IP addresses, or other personal data, unless you type them into the question.

## API key

The API key you enter is stored by Dify in your workspace credentials. The plugin sends it only in the `Authorization` header to the MaxAEO endpoint you selected (`maxaeo.ai` or `maxaeo.cn`). It is not logged and is not included in tool output or error messages.

## What this plugin stores

Nothing. The plugin has no database, file storage, logging, or analytics of its own.

## Third-party processing

MaxAEO stores each task (question, platform, answer, sources) in your MaxAEO account so you can fetch results and see usage and billing. How MaxAEO handles this data is described in its privacy policy:

- International (maxaeo.ai): https://maxaeo.ai/privacy-policy/
- China mainland (maxaeo.cn): https://maxaeo.cn/privacy-policy/

## Contact

support@maxaeo.ai
