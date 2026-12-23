from __future__ import annotations

import http.client
import json
import os
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit


class ModelError(RuntimeError):
    pass


@dataclass
class ChatClient:
    base_url: str
    model: str
    api_key: str = field(default="", repr=False)
    timeout: float = 120
    max_tokens: int | None = None
    retries: int = 2
    calls: int = field(init=False, default=0)

    def __post_init__(self) -> None:
        url = urlsplit(self.base_url)
        if url.scheme not in {"http", "https"} or not url.hostname:
            raise ValueError("Set HYPERMCTS_BASE_URL to the API base URL, including its version path.")
        if url.username or url.password or url.query or url.fragment:
            raise ValueError("Use a base URL without credentials, a query or a fragment.")
        if url.hostname.endswith(".example") or not self.model or self.model == "your-model":
            raise ValueError("Configure the model endpoint and model name before running a task.")
        if self.timeout <= 0 or self.retries < 0 or (self.max_tokens is not None and self.max_tokens < 1):
            raise ValueError("Invalid timeout, retries or token limit.")
        self._url = url

    @classmethod
    def from_env(cls, model: str | None = None, **options) -> ChatClient:
        return cls(
            base_url=os.getenv("HYPERMCTS_BASE_URL", "").strip(),
            model=model or os.getenv("HYPERMCTS_MODEL", "").strip(),
            api_key=os.getenv("HYPERMCTS_API_KEY", "").strip(),
            **options,
        )

    def _post(self, payload: bytes) -> tuple[int, bytes]:
        url = self._url
        transport = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
        path = url.path.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        connection = transport(url.hostname, url.port, timeout=self.timeout)
        try:
            connection.request("POST", path, body=payload, headers=headers)
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def complete(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        request = {"model": self.model, "messages": messages}
        if tools:
            request["tools"] = tools
        if self.max_tokens is not None:
            request["max_tokens"] = self.max_tokens
        payload = json.dumps(request, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.calls += 1
        for attempt in range(self.retries + 1):
            try:
                status, body = self._post(payload)
            except (OSError, http.client.HTTPException):
                if attempt == self.retries:
                    raise ModelError("Model connection failed. Check the endpoint and timeout.") from None
            else:
                if status == 200:
                    return self._message(body)
                if status not in (408, 429, 500, 502, 503, 504) or attempt == self.retries:
                    raise ModelError(f"Model request failed with HTTP {status}.")
            time.sleep(2**attempt)
        raise ModelError("Request retries exhausted.")

    @staticmethod
    def _message(body: bytes) -> dict:
        try:
            choice = json.loads(body)["choices"][0]
            if choice.get("finish_reason") == "length":
                raise ModelError("Model response was truncated. Increase the token limit.")
            message = choice["message"]
            calls = message.get("tool_calls") or []
            content = message.get("content") or ""
            if not isinstance(content, str) or not isinstance(calls, list):
                raise ValueError
            result = {"role": "assistant", "content": content}
            if calls:
                result["tool_calls"] = []
                for index, call in enumerate(calls):
                    function = call["function"]
                    name = function["name"]
                    if not isinstance(name, str) or not name:
                        raise ValueError
                    arguments = function.get("arguments", "{}")
                    if isinstance(arguments, dict):
                        arguments = json.dumps(arguments, ensure_ascii=False)
                    if not isinstance(arguments, str):
                        raise ValueError
                    result["tool_calls"].append({
                        "id": call.get("id") or f"call_{index}",
                        "type": "function",
                        "function": {"name": name, "arguments": arguments},
                    })
            return result
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise ModelError("Expected an assistant message in a Chat Completions response.") from None
