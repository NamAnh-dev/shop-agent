"""Gọi LLM có tool calling. Mọi client có cùng hàm:

    chat(messages, tools) -> {"content": str, "tool_calls": [{"id": str, "name": str, "arguments": dict}]}

Bên trong agent, lịch sử hội thoại luôn ở một định dạng chung (kiểu OpenAI):
    {"role": "user", "content": ...}
    {"role": "assistant", "content": ..., "tool_calls": [{"id", "name", "arguments"}]}
    {"role": "tool", "tool_call_id": ..., "name": ..., "content": "<kết quả dạng JSON>"}
Mỗi client tự đổi sang định dạng riêng của nhà cung cấp. Đổi model không phải sửa agent.
"""

import json
import os
import time
import uuid

import requests


class OllamaChat:
    """Model mở chạy trên máy bằng Ollama (http://localhost:11434)."""

    def __init__(self, model: str, think: bool | None = None, host: str | None = None, timeout: int = 600):
        self.model = model
        self.think = think
        # Trong Docker, Ollama nằm ngoài container nên địa chỉ khác localhost (xem docker-compose.yml)
        self.host = host or os.environ.get("OLLAMA_URL", "http://localhost:11434")
        self.timeout = timeout

    def _to_ollama(self, message: dict) -> dict:
        if message["role"] == "assistant" and message.get("tool_calls"):
            return {"role": "assistant", "content": message.get("content") or "",
                    "tool_calls": [{"function": {"name": c["name"], "arguments": c["arguments"]}}
                                   for c in message["tool_calls"]]}
        if message["role"] == "tool":
            return {"role": "tool", "tool_name": message["name"], "content": message["content"]}
        return {"role": message["role"], "content": message.get("content") or ""}

    def chat(self, messages: list[dict], tools: list[dict]) -> dict:
        body = {"model": self.model, "messages": [self._to_ollama(m) for m in messages], "tools": tools,
                "stream": False, "options": {"temperature": 0, "seed": 0, "num_ctx": 8192}}
        if self.think is not None:
            body["think"] = self.think
        response = requests.post(f"{self.host}/api/chat", json=body, timeout=self.timeout)
        response.raise_for_status()
        message = response.json()["message"]
        calls = [{"id": c.get("id") or f"call_{uuid.uuid4().hex[:8]}", "name": c["function"]["name"],
                  "arguments": c["function"].get("arguments") or {}}
                 for c in message.get("tool_calls") or []]
        return {"content": message.get("content") or "", "tool_calls": calls}


class GeminiChat:
    """Gemini qua cổng tương thích OpenAI (cần biến môi trường GEMINI_API_KEY)."""

    URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"

    def __init__(self, model: str | None = None, requests_per_minute: int = 10, max_retries: int = 5):
        self.model = model or os.environ.get("GEMINI_MODEL", "gemini-flash-lite-latest")
        self.api_key = os.environ.get("GEMINI_API_KEY")
        if not self.api_key:
            raise RuntimeError("Chưa có biến môi trường GEMINI_API_KEY (tạo key miễn phí ở aistudio.google.com).")
        self.min_interval = 60 / requests_per_minute
        self.max_retries = max_retries
        self._last_call = 0.0

    @staticmethod
    def _to_openai(message: dict) -> dict:
        if message["role"] == "assistant" and message.get("tool_calls"):
            return {"role": "assistant", "content": message.get("content") or None,
                    "tool_calls": [{"id": c["id"], "type": "function",
                                    "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
                                   for c in message["tool_calls"]]}
        if message["role"] == "tool":
            return {"role": "tool", "tool_call_id": message["tool_call_id"], "content": message["content"]}
        return {"role": message["role"], "content": message.get("content") or ""}

    def chat(self, messages: list[dict], tools: list[dict]) -> dict:
        body = {"model": self.model, "messages": [self._to_openai(m) for m in messages], "tools": tools,
                "temperature": 0}
        for attempt in range(self.max_retries):
            wait = self.min_interval - (time.time() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.time()
            response = requests.post(self.URL, json=body, headers={"Authorization": f"Bearer {self.api_key}"},
                                     timeout=120)
            if response.status_code == 429:  # hết lượt gọi trong phút: chờ rồi thử lại
                time.sleep(30 * (attempt + 1))
                continue
            response.raise_for_status()
            message = response.json()["choices"][0]["message"]
            calls = [{"id": c["id"], "name": c["function"]["name"],
                      "arguments": json.loads(c["function"].get("arguments") or "{}")}
                     for c in message.get("tool_calls") or []]
            return {"content": message.get("content") or "", "tool_calls": calls}
        raise RuntimeError("Gemini từ chối liên tục (hết lượt miễn phí?).")


class ScriptedLLM:
    """LLM giả: trả lần lượt các câu trả lời viết sẵn. Dùng cho test (không cần mạng, không cần GPU)
    và để đóng vai một model "cố tình làm sai" khi kiểm tra các ràng buộc an toàn của hệ thống."""

    def __init__(self, responses: list[dict]):
        self.responses = list(responses)
        self.seen_messages: list[list[dict]] = []

    def chat(self, messages: list[dict], tools: list[dict]) -> dict:
        self.seen_messages.append(list(messages))
        if not self.responses:
            return {"content": "(hết kịch bản)", "tool_calls": []}
        response = self.responses.pop(0)
        calls = [{"id": f"call_{i}", **call} for i, call in enumerate(response.get("tool_calls", []))]
        return {"content": response.get("content", ""), "tool_calls": calls}
