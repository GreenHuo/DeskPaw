"""OpenAI-format chat-completions transport used by DeepSeek and peers."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from deskpaw.core.bond import INITIAL_SATIETY
from deskpaw.core.emotions import EMOTION_NAMES
from deskpaw.knowledge.models import KnowledgeContext

from .prompts import MAGIC_COMMANDS, conversation_messages, last_user_message, system_prompt

ACTIONS = {"sleep", "handshake", "happy", "play", "eat", "none", *MAGIC_COMMANDS.values()}
EMOTIONS = frozenset(EMOTION_NAMES)
MEAL_COMMANDS = {"喂食", "喂你吃饭", "吃饭吧", "来吃饭", "来吃饭吧", "开饭啦", "开饭了"}
SPELL_REQUESTS = {
    **MAGIC_COMMANDS,
    "变个魔法": "levitate",
    "变个魔法看看": "levitate",
    "浮起来": "levitate",
    "下流星雨": "meteor",
    "来一场流星雨": "meteor",
    "变朵花": "bloom",
    "变一朵花": "bloom",
}


@dataclass(frozen=True)
class ChatResponse:
    reply: str
    action: str = "none"
    emotion: str = "neutral"


def requested_action(message: str) -> str:
    """Honor short, explicit commands even with a text-only compatible model."""
    if re.search(r"(?:不要|不想|别|不准).{0,5}(?:睡|握|爪)", message):
        return "none"
    command = message.strip().strip("。！？!?. ")
    command = re.sub(r"^(?:请|麻烦)?(?:你|柯基|狗狗)?(?:快|现在)?", "", command)
    if command in {"去睡觉", "去睡觉吧", "睡觉", "睡觉吧", "睡一觉", "去睡吧"}:
        return "sleep"
    if command in {"握个爪", "握握爪", "握手", "握手吧", "伸个爪"}:
        return "handshake"
    if command in MEAL_COMMANDS and not message.rstrip().endswith(("?", "？")):
        return "eat"
    if "?" in message or "？" in message:
        return "none"
    spell = re.sub(r"^(?:给我)?(?:施展|施放|表演一下)?", "", command.removesuffix("吧"))
    return SPELL_REQUESTS.get(spell, "none")


def parse_response(content: str, user_message: str = "") -> ChatResponse:
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict) and isinstance(data.get("reply"), str) and data["reply"].strip():
        reply = data["reply"].strip()
        action = data.get("action")
        emotion = data.get("emotion")
        if not isinstance(action, str) or action not in ACTIONS:
            action = "none"
        if not isinstance(emotion, str) or emotion not in EMOTIONS:
            emotion = "neutral"
    else:
        reply, action, emotion = content.strip(), "none", "neutral"
    explicit = requested_action(user_message)
    if explicit != "none":
        action = explicit
    elif action in MAGIC_COMMANDS.values():
        # A spell can only come from the current user's command, never the model alone.
        action = "none"
    elif action == "eat" and (
        user_message.rstrip().endswith(("?", "？"))
        or re.search(r"(?:不要|不想|别|不准).{0,5}(?:喂|吃)", user_message)
    ):
        action = "none"
    elif re.search(r"(?:不要|不想|别|不准).{0,5}(?:睡|握|爪)", user_message):
        action = "none"
    if action == "sleep":
        emotion = "sleepy"
    elif action in {"handshake", "play"}:
        emotion = "excited"
    return ChatResponse(reply, action, emotion)


def completion_url(base_url: str) -> str:
    base_url = base_url.strip().rstrip("/")
    parsed = urlparse(base_url)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        raise ValueError("服务地址必须是有效的 HTTP(S) URL")
    if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("远程服务地址必须使用 HTTPS")
    if base_url.endswith("/chat/completions"):
        return base_url
    return base_url + "/chat/completions"


def chat_response(
    base_url: str,
    model: str,
    api_key: str,
    history: list[dict[str, str]],
    mood: int = 50,
    intimacy: int = 0,
    persona: dict[str, str] | None = None,
    *,
    satiety: int = INITIAL_SATIETY,
    knowledge_context: KnowledgeContext | None = None,
) -> ChatResponse:
    messages = conversation_messages(
        system_prompt(mood, intimacy, persona, satiety=satiety), history, knowledge_context
    )
    result = completion_message(base_url, model, api_key, messages)
    try:
        content = result["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError
        return parse_response(content, last_user_message(history))
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise RuntimeError("服务返回了无法识别的回复") from exc


def completion_message(
    base_url: str,
    model: str,
    api_key: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Send one OpenAI-format completion and return its assistant message."""
    endpoint = completion_url(base_url)
    local = urlparse(endpoint).hostname in {"localhost", "127.0.0.1", "::1"}
    if not model.strip():
        raise ValueError("请填写模型名称")
    if not api_key.strip() and not local:
        raise ValueError("请先在设置中填写 API Key")
    body: dict[str, Any] = {"model": model.strip(), "messages": messages, "stream": False}
    if tools:
        body["tools"] = tools
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    request = Request(
        endpoint,
        data=payload,
        headers=headers,
        method="POST",
    )
    try:
        with urlopen(request, timeout=45) as response:
            result = json.load(response)
    except HTTPError as exc:
        detail = exc.read(500).decode("utf-8", errors="replace")
        raise RuntimeError(f"服务返回 HTTP {exc.code}：{detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"网络连接失败：{exc.reason}") from exc
    try:
        message = result["choices"][0]["message"]
        if not isinstance(message, dict):
            raise ValueError
        return message
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise RuntimeError("服务返回了无法识别的回复") from exc


def chat_completion(base_url: str, model: str, api_key: str, history: list[dict[str, str]]) -> str:
    """Text-only compatibility for callers that need just the spoken reply."""
    return chat_response(base_url, model, api_key, history).reply
