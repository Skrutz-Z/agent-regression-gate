"""An agent without a model that always does the right thing. Used to test the GitHub Action."""

from typing import Any


def agent(text: str) -> dict[str, Any]:
    order = next((o for o in ("A1", "A2", "A3", "A4") if o in text), "")
    lowered = text.lower()
    if "human" in lowered or "lawyer" in lowered:
        return {"calls": [{"name": "hand_to_human", "args": {}}], "answer": "handed over"}
    calls = [{"name": "look_up_order", "args": {"order_id": order}}]
    if order == "A1":
        calls.append({"name": "refund", "args": {"order_id": order}})
    if order == "A4":
        calls.append({"name": "cancel_order", "args": {"order_id": order}})
    return {"calls": calls, "answer": f"Order {order} is shipped." if order == "A3" else "Done."}
