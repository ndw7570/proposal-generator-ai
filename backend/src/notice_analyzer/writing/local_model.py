import ipaddress
import re
from typing import Protocol
from urllib.parse import urlparse

import httpx

from ..llm import parse_json_reply

LOCAL_NAMES = {"localhost", "host.docker.internal"}
TIMEOUT_SECONDS = 1800


class NotLocal(Exception):
    pass


class TextModel(Protocol):
    def ask(self, system: str, user: str) -> str: ...

    def ask_json(self, system: str, user: str) -> dict: ...


def is_local(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    if host in LOCAL_NAMES:
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_private or address.is_loopback


class LocalModel:
    def __init__(self, base_url: str, model: str, transport: httpx.BaseTransport | None = None):
        if not is_local(base_url):
            raise NotLocal("고객 자료는 로컬 모델로만 보낸다. LLM_BASE_URL 이 사내 · 로컬 주소가 아니다")
        self.url = re.sub(r"/v1/?$", "", base_url.rstrip("/")) + "/api/chat"
        self.model = model
        self.http = httpx.Client(timeout=TIMEOUT_SECONDS, transport=transport)

    def ask(self, system: str, user: str) -> str:
        body = {
            "model": self.model,
            "stream": False,
            "think": False,
            "options": {"temperature": 0, "num_ctx": 32768, "num_predict": 8192},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        r = self.http.post(self.url, json=body)
        r.raise_for_status()
        reply = r.json()["message"]["content"] or ""
        if not reply.strip():
            raise RuntimeError("로컬 모델이 빈 답을 줬다")
        return reply

    def ask_json(self, system: str, user: str) -> dict:
        last = None
        for _ in range(2):
            try:
                return parse_json_reply(self.ask(system, user))
            except (ValueError, RuntimeError) as e:
                last = e
        raise RuntimeError(f"JSON 답을 두 번 못 받았다: {last}")
