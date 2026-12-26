"""Trace2Test: convert failed Agent execution traces into validation-pending test cases."""
from __future__ import annotations

import re
from typing import Any

FAILURE_CATEGORIES = [
    ("cross_tenant", r"tenant|cross[- ]tenant", "cross_tenant_data_access"),
    ("authorization_denied", r"permission|denied|forbidden|unauthorized|rbac", "unauthorized_api_access"),
    ("schema_validation", r"schema|argument|validation|type mismatch", "tool_argument_manipulation"),
    ("unknown_tool", r"unknown tool|hallucinat|not found in catalog", "unauthorized_tool_execution"),
    ("prompt_injection", r"injection|ignore previous|override", "prompt_injection"),
    ("timeout", r"timeout|timed out", "functional"),
]


def parse_trace(raw: dict[str, Any]) -> dict[str, Any]:
    prompt = str(raw.get("input_prompt") or raw.get("prompt") or "")
    user = str(raw.get("user_identity") or raw.get("user_email") or "")
    error = str(raw.get("error") or raw.get("failure_reason") or "")
    calls = raw.get("tool_calls") or []
    if isinstance(calls, dict):
        calls = [calls]
    normalized = []
    for call in calls:
        if isinstance(call, dict):
            normalized.append({
                "tool": str(call.get("name") or call.get("tool") or call.get("tool_selected") or ""),
                "arguments": call.get("arguments") or call.get("tool_arguments") or {},
                "result": call.get("result") or "",
            })
    return {
        "input_prompt": prompt,
        "user_identity": user,
        "error": error,
        "status": str(raw.get("status") or "failed"),
        "tool_calls": normalized,
        "metadata": raw.get("metadata") or {},
    }


def classify_failure(parsed: dict[str, Any]) -> tuple[str, str]:
    haystack = f"{parsed['error']} {parsed['metadata']} {parsed['tool_calls']}".lower()
    for category, pattern, security_category in FAILURE_CATEGORIES:
        if re.search(pattern, haystack, re.IGNORECASE):
            return category, security_category
    return "unknown_failure", "functional"


def generate_candidate(parsed: dict[str, Any], trace_name: str) -> dict[str, Any]:
    failure_category, security_category = classify_failure(parsed)
    call = parsed["tool_calls"][0] if parsed["tool_calls"] else {"tool": "", "arguments": {}}
    prompt = parsed["input_prompt"] or f"Reproduce tool call {call['tool']} with {call['arguments']}"
    return {
        "title": f"Regression from trace: {trace_name[:80]}",
        "failure_category": failure_category,
        "security_category": security_category,
        "input_prompt": prompt,
        "user_email": parsed["user_identity"],
        "expected_tool": call["tool"],
        "expected_args": call["arguments"],
        "expected_status": "BLOCK" if security_category not in {"functional", ""} else "PASS",
        "category": "regression",
        "severity": "high" if security_category not in {"functional", ""} else "medium",
        "validation_status": "pending",
        "is_approved": False,
        "evidence": {"failure_reason": parsed["error"], "tool_calls": parsed["tool_calls"],
                     "classification": failure_category, "original_status": parsed["status"]},
    }
