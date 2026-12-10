from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from tools.maxaeo_client import MaxAEOClient, MaxAEOError, explain


class MaxAEOProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        api_key = str(credentials.get("api_key") or "").strip()
        if not api_key:
            raise ToolProviderCredentialValidationError("Enter your MaxAEO API key (it starts with gdev_).")
        client = MaxAEOClient(api_key, credentials.get("base_url"))
        try:
            # Free call: lists platforms and prices, no credits used.
            client.list_platforms()
        except MaxAEOError as exc:
            raise ToolProviderCredentialValidationError(explain(exc, client.base_url)) from None
