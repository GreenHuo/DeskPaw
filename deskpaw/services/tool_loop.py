"""Model conversation and result handling shared by the MCP agents."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .ai import ChatResponse, parse_response
from .prompts import last_user_message


@dataclass
class ToolResult:
    payload: dict[str, Any]
    output: Path | None = None


def _tool_text(result: dict[str, Any]) -> str:
    parts = [
        item.get("text", "")
        for item in result.get("content", [])
        if isinstance(item, dict) and item.get("type") == "text"
    ]
    if parts:
        content = "\n".join(parts)[:8000]
    elif result.get("structuredContent") is not None:
        content = json.dumps(result["structuredContent"], ensure_ascii=False, default=str)[:8000]
    else:
        kinds = [
            item.get("type", "unknown")
            for item in result.get("content", [])
            if isinstance(item, dict)
        ]
        content = "工具返回了非文本内容：" + ", ".join(kinds) if kinds else "工具未返回内容"
    return f"工具出错：{content}" if result.get("isError") else content


def final_response(
    content: Any, history: list[dict[str, str]], output: Path | None = None
) -> ChatResponse:
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("模型没有返回可读的任务结果")
    response = parse_response(content, last_user_message(history))
    if output is not None and str(output) not in response.reply:
        return ChatResponse(f"{response.reply}\n文件：{output}", response.action, response.emotion)
    return response


def _tool_call_message(answer: dict[str, Any], calls: list[dict[str, Any]]) -> dict[str, Any]:
    message: dict[str, Any] = {
        "role": "assistant",
        "content": answer.get("content"),
        "tool_calls": calls,
    }
    if answer.get("reasoning_content") is not None:
        message["reasoning_content"] = answer["reasoning_content"]
    return message


def run_tool_loop(
    complete: Callable[..., dict[str, Any]],
    messages: list[dict[str, Any]],
    history: list[dict[str, str]],
    tools: list[dict[str, Any]],
    invoke: Callable[[dict[str, Any]], ToolResult | ChatResponse],
    *,
    rounds: int,
    finish_after_write: bool = False,
    progress: Callable[[str], None] | None = None,
) -> ChatResponse:
    output = None
    for round_number in range(rounds):
        if progress:
            progress("正在规划工具步骤…")
        answer = complete(messages, tools if round_number < rounds - 1 else None)
        calls = answer.get("tool_calls") or []
        if not calls:
            return final_response(answer.get("content"), history, output)
        if not isinstance(calls, list):
            raise RuntimeError("模型返回的工具调用格式无效")
        messages.append(_tool_call_message(answer, calls))
        for call in calls:
            if not isinstance(call, dict) or not isinstance(call.get("function"), dict):
                raise RuntimeError("模型返回的工具调用格式无效")
            try:
                result = invoke(call["function"])
            except (TypeError, ValueError) as exc:
                result = ToolResult(
                    {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
                )
            if isinstance(result, ChatResponse):
                return result
            if result.output is not None:
                output = result.output
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id", ""),
                    "content": _tool_text(result.payload),
                }
            )
        if finish_after_write and output is not None:
            answer = complete(messages)
            return final_response(answer.get("content"), history, output)
    raise RuntimeError("任务步骤过多，请把要求拆成更小的任务")
