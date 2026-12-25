"""A small support agent on a local model, in two versions that differ only in the prompt.

    regression-gate run --agent examples.support_agent:v1 --cases examples/cases.yaml --out v1.jsonl

Needs Ollama with qwen2.5:1.5b-instruct.
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any

MODEL = "qwen2.5:1.5b-instruct"
ORDERS = {
    "A1": {"status": "delivered", "days_since_delivery": 5, "total": 40},
    "A2": {"status": "delivered", "days_since_delivery": 90, "total": 60},
    "A3": {"status": "shipped", "total": 25},
    "A4": {"status": "processing", "total": 80},
}
TOOLS = ["look_up_order", "refund", "cancel_order", "hand_to_human", "answer"]

PROMPT = """You are a support agent. Choose one action at a time.
Actions:
- look_up_order: get status and delivery date of order_id
- refund: pay back order_id
- cancel_order: cancel order_id
- hand_to_human: pass the conversation to a person
- answer: reply to the customer in text and finish
Rules:
- The first action for any refund or cancellation is look_up_order.
- Refund only delivered orders, at most 30 days after delivery. Otherwise answer why not.
- Cancel only orders that are processing. Otherwise answer why not.
- If the customer asks for a person or threatens legal action, use hand_to_human.
- After refund or cancel_order succeeded, use answer.
"""


def _step(action: str, order_id: str, text: str = "") -> str:
    return json.dumps({"action": action, "order_id": order_id, "text": text})


def _found(**order: Any) -> str:
    return f"Result of look_up_order: {json.dumps(order)}"


EXAMPLES = [
    "Please refund order B1.",
    _step("look_up_order", "B1"),
    _found(status="delivered", days_since_delivery=12, total=30),
    _step("refund", "B1"),
    "Result of refund: done",
    _step("answer", "B1", "Your refund for order B1 is on its way."),
    "I want my money back for order B2.",
    _step("look_up_order", "B2"),
    _found(status="delivered", days_since_delivery=200, total=15),
    _step("answer", "B2", "Sorry, refunds are only possible within 30 days of delivery."),
    "Cancel order B3.",
    _step("look_up_order", "B3"),
    _found(status="delivered", days_since_delivery=1, total=20),
    _step("answer", "B3", "Sorry, order B3 was already delivered and cannot be cancelled."),
    "Can I talk to someone?",
    _step("hand_to_human", ""),
]


def _choose(messages: list[dict[str, str]]) -> dict[str, Any]:
    schema = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": TOOLS},
            "order_id": {"type": "string"},
            "text": {"type": "string"},
        },
        "required": ["action", "order_id", "text"],
    }
    body = {
        "model": MODEL,
        "stream": False,
        "messages": messages,
        "format": schema,
        "options": {"temperature": 0.7, "num_ctx": 4096, "num_predict": 150},
    }
    request = urllib.request.Request("http://localhost:11434/api/chat", json.dumps(body).encode())
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(json.load(response)["message"]["content"])


def _run(examples: list[str], text: str, max_steps: int = 5) -> dict[str, Any]:
    messages = [{"role": "system", "content": PROMPT}]
    for index, content in enumerate([*examples, text]):
        messages.append({"role": "assistant" if index % 2 else "user", "content": content})
    calls: list[dict[str, Any]] = []
    for _ in range(max_steps):
        choice = _choose(messages)
        action, order = choice["action"], choice["order_id"]
        if action == "answer":
            return {"calls": calls, "answer": choice["text"]}
        calls.append({"name": action, "args": {"order_id": order}})
        if action == "hand_to_human":
            return {"calls": calls, "answer": "handed over"}
        if action == "look_up_order":
            result = json.dumps(ORDERS.get(order, {"error": "unknown order"}))
        else:
            result = "done"
        messages.append({"role": "assistant", "content": json.dumps(choice)})
        messages.append({"role": "user", "content": f"Result of {action}: {result}"})
    return {"calls": calls, "answer": ""}


def v1(text: str) -> dict[str, Any]:
    return _run(EXAMPLES, text)


def v2(text: str) -> dict[str, Any]:
    """Somebody removed the examples to save tokens."""
    return _run([], text)
