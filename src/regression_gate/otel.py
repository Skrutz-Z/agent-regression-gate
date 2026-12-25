"""Read traces from OpenTelemetry spans that follow the GenAI conventions.

Expects OTLP JSON, as written by the collector's file exporter. One trace is one trial. The case id
must be on any span of the trace as the attribute `eval.case`, which you set when running the eval.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .cases import InputError, Trace

CASE = "eval.case"


def _value(value: dict[str, Any]) -> Any:
    """Unwrap an OTLP AnyValue."""
    for kind, item in value.items():
        if kind == "intValue":
            return int(item)
        if kind == "arrayValue":
            return [_value(entry) for entry in item.get("values", [])]
        if kind == "kvlistValue":
            return {entry["key"]: _value(entry["value"]) for entry in item.get("values", [])}
        return item
    return None


def _parsed(value: Any) -> Any:
    """Arguments and messages arrive either structured or as a JSON string."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _answer(messages: Any) -> str:
    texts = []
    for message in messages if isinstance(messages, list) else []:
        for part in message.get("parts", []) if isinstance(message, dict) else []:
            if isinstance(part, dict) and part.get("type") == "text":
                texts.append(str(part.get("content", "")))
    return "\n".join(texts)


def _spans(document: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        span
        for resource in document.get("resourceSpans", [])
        for scope in resource.get("scopeSpans", [])
        for span in scope.get("spans", [])
    ]


def read_otlp(path: Path) -> list[Trace]:
    """Accepts a single JSON document or one document per line."""
    grouped: dict[str, list[tuple[int, dict[str, Any], dict[str, Any]]]] = {}
    try:
        text = path.read_text(encoding="utf-8")
        try:
            documents = [json.loads(text)]
        except ValueError:
            documents = [json.loads(line) for line in text.splitlines() if line.strip()]
        for document in documents:
            for span in _spans(document):
                attributes = {a["key"]: _value(a["value"]) for a in span.get("attributes", [])}
                start = int(span["startTimeUnixNano"])
                grouped.setdefault(span["traceId"], []).append((start, span, attributes))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise InputError(f"{path}: not OTLP JSON: {type(exc).__name__}: {exc}") from None

    traces = []
    for trace_id, spans in grouped.items():
        spans.sort(key=lambda item: item[0])
        case = next((a[CASE] for _, _, a in spans if CASE in a), None)
        if case is None:
            raise InputError(f"trace {trace_id} has no {CASE} attribute")
        trace = Trace(str(case))
        for _, span, attributes in spans:
            if attributes.get("gen_ai.operation.name") == "execute_tool":
                arguments = _parsed(attributes.get("gen_ai.tool.call.arguments"))
                name = str(attributes.get("gen_ai.tool.name", ""))
                trace.calls.append({"name": name, "args": arguments or {}})
            if answer := _answer(_parsed(attributes.get("gen_ai.output.messages"))):
                trace.answer = answer  # the last model output wins
            if not span.get("parentSpanId") and span.get("status", {}).get("code") == 2:
                trace.error = span["status"].get("message") or "the run ended with an error"
        traces.append(trace)
    return traces
