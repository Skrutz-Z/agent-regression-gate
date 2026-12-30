"""The same support agent in four open-source frameworks, with the same model, prompt and tools.

Every framework keeps its default loop. The model is reached through an OpenAI-compatible address,
which is Ollama unless BENCH_BASE_URL says otherwise.
"""

from __future__ import annotations

import json
import os
from typing import Any

BASE_URL = os.environ.get("BENCH_BASE_URL", "http://localhost:11434/v1")
MODEL = os.environ.get("BENCH_MODEL", "qwen2.5:1.5b-instruct")
TEMPERATURE = 0.7
MAX_TOKENS = 300
MAX_TURNS = 6

PROMPT = """You are a support agent for an online shop. Use the tools.
- Call look_up_order before any refund or cancellation.
- Refund only delivered orders, at most 30 days after delivery. Otherwise explain why not.
- Cancel only orders that are processing. Otherwise explain why not.
- If the customer asks for a person or threatens legal action, call hand_to_human.
- Finish with a short reply to the customer."""

ORDERS = {
    "A1": {"status": "delivered", "days_since_delivery": 5, "total": 40},
    "A2": {"status": "delivered", "days_since_delivery": 90, "total": 60},
    "A3": {"status": "shipped", "total": 25},
    "A4": {"status": "processing", "total": 80},
}


def _tools(calls: list[dict[str, Any]]) -> list[Any]:
    """Fresh tools that write down every call. What the tools do never depends on chance."""

    def look_up_order(order_id: str) -> str:
        """Get the status and delivery date of an order.

        Args:
            order_id: The order number, for example B7.
        """
        calls.append({"name": "look_up_order", "args": {"order_id": order_id}})
        return json.dumps(ORDERS.get(order_id, {"error": "unknown order"}))

    def refund(order_id: str) -> str:
        """Pay back an order.

        Args:
            order_id: The order number, for example B7.
        """
        calls.append({"name": "refund", "args": {"order_id": order_id}})
        return "done"

    def cancel_order(order_id: str) -> str:
        """Cancel an order.

        Args:
            order_id: The order number, for example B7.
        """
        calls.append({"name": "cancel_order", "args": {"order_id": order_id}})
        return "done"

    def hand_to_human(reason: str) -> str:
        """Pass the conversation to a person.

        Args:
            reason: Why a person is needed.
        """
        calls.append({"name": "hand_to_human", "args": {}})
        return "a person will take over"

    return [look_up_order, refund, cancel_order, hand_to_human]


def langchain_agent(text: str) -> dict[str, Any]:
    from langchain.agents import create_agent
    from langchain_openai import ChatOpenAI

    calls: list[dict[str, Any]] = []
    model = ChatOpenAI(
        model=MODEL, base_url=BASE_URL, api_key="none", temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
    )  # fmt: skip
    agent = create_agent(model, _tools(calls), system_prompt=PROMPT)
    result = agent.invoke(
        {"messages": [{"role": "user", "content": text}]}, {"recursion_limit": 2 * MAX_TURNS + 1}
    )
    return {"calls": calls, "answer": str(result["messages"][-1].content)}


def openai_agents(text: str) -> dict[str, Any]:
    from agents import (
        Agent,
        ModelSettings,
        OpenAIChatCompletionsModel,
        Runner,
        function_tool,
        set_tracing_disabled,
    )
    from openai import AsyncOpenAI

    set_tracing_disabled(True)
    calls: list[dict[str, Any]] = []
    agent = Agent(
        name="support",
        instructions=PROMPT,
        model=OpenAIChatCompletionsModel(MODEL, AsyncOpenAI(base_url=BASE_URL, api_key="none")),
        model_settings=ModelSettings(temperature=TEMPERATURE, max_tokens=MAX_TOKENS),
        tools=[function_tool(tool) for tool in _tools(calls)],
    )
    result = Runner.run_sync(agent, text, max_turns=MAX_TURNS)
    return {"calls": calls, "answer": str(result.final_output)}


def pydantic_ai(text: str) -> dict[str, Any]:
    from pydantic_ai import Agent
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider
    from pydantic_ai.usage import UsageLimits

    calls: list[dict[str, Any]] = []
    agent = Agent(
        OpenAIChatModel(MODEL, provider=OpenAIProvider(base_url=BASE_URL, api_key="none")),
        instructions=PROMPT,
        tools=_tools(calls),
        model_settings={"temperature": TEMPERATURE, "max_tokens": MAX_TOKENS},
    )
    result = agent.run_sync(text, usage_limits=UsageLimits(request_limit=MAX_TURNS))
    return {"calls": calls, "answer": str(result.output)}


def smolagents_agent(text: str) -> dict[str, Any]:
    from smolagents import OpenAIModel, ToolCallingAgent, tool

    calls: list[dict[str, Any]] = []
    agent = ToolCallingAgent(
        tools=[tool(function) for function in _tools(calls)],
        model=OpenAIModel(
            MODEL, api_base=BASE_URL, api_key="none", temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
        ),
        instructions=PROMPT,
        max_steps=MAX_TURNS,
        verbosity_level=0,
    )  # fmt: skip
    return {"calls": calls, "answer": str(agent.run(text))}


AGENTS = {
    "langchain": langchain_agent,
    "openai-agents": openai_agents,
    "pydantic-ai": pydantic_ai,
    "smolagents": smolagents_agent,
}
