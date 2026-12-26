"""API Drift Radar: compare OpenAPI specifications and produce impact reports."""
from __future__ import annotations

from typing import Any

from app.integrations.rest import parse_openapi


def compare_specs(baseline_content: str, target_content: str,
                  tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    base = parse_openapi(baseline_content)
    target = parse_openapi(target_content)
    base_map = {(e["method"], e["path"]): e for e in base["endpoints"]}
    target_map = {(e["method"], e["path"]): e for e in target["endpoints"]}
    changes: list[dict[str, Any]] = []

    for key, old in base_map.items():
        if key not in target_map:
            changes.append({"type": "endpoint_removed", "severity": "critical",
                            "endpoint": f"{key[0]} {key[1]}", "detail": "Endpoint removed in target specification"})
    for key, new in target_map.items():
        if key not in base_map:
            changes.append({"type": "endpoint_added", "severity": "info",
                            "endpoint": f"{key[0]} {key[1]}", "detail": "New endpoint added"})
            continue
        old = base_map[key]
        old_params = {p["name"]: p for p in old["parameters"]}
        new_params = {p["name"]: p for p in new["parameters"]}
        for name, param in old_params.items():
            if name not in new_params:
                changes.append({"type": "parameter_removed", "severity": "high",
                                "endpoint": f"{key[0]} {key[1]}", "detail": f"Parameter '{name}' removed"})
            elif param["type"] != new_params[name]["type"]:
                changes.append({"type": "parameter_type_changed", "severity": "high",
                                "endpoint": f"{key[0]} {key[1]}",
                                "detail": f"Parameter '{name}' type {param['type']} -> {new_params[name]['type']}"})
            elif param["required"] != new_params[name]["required"]:
                changes.append({"type": "parameter_required_changed", "severity": "medium",
                                "endpoint": f"{key[0]} {key[1]}",
                                "detail": f"Parameter '{name}' required {param['required']} -> {new_params[name]['required']}"})
        for name in new_params:
            if name not in old_params:
                changes.append({"type": "parameter_added", "severity": "low",
                                "endpoint": f"{key[0]} {key[1]}", "detail": f"Parameter '{name}' added"})
        if set(old["security"]) != set(new["security"]):
            changes.append({"type": "authentication_changed", "severity": "critical",
                            "endpoint": f"{key[0]} {key[1]}",
                            "detail": f"Security requirement {old['security']} -> {new['security']}"})
        if set(old["responses"]) != set(new["responses"]):
            changes.append({"type": "responses_changed", "severity": "medium",
                            "endpoint": f"{key[0]} {key[1]}",
                            "detail": f"Responses {sorted(old['responses'])} -> {sorted(new['responses'])}"})

    if set(base["security_schemes"]) != set(target["security_schemes"]):
        changes.append({"type": "security_schemes_changed", "severity": "critical",
                        "endpoint": "(global)",
                        "detail": f"Schemes {base['security_schemes']} -> {target['security_schemes']}"})

    affected_tools = []
    for tool in tools or []:
        endpoint = str(tool.get("endpoint", ""))
        schema = tool.get("input_schema") or {}
        for change in changes:
            if endpoint and (endpoint == change["endpoint"] or endpoint.split(" ")[-1] == change["endpoint"].split(" ")[-1]):
                affected_tools.append({"tool": tool["name"], "change": change["type"],
                                       "endpoint": change["endpoint"]})
            elif change["type"].startswith("parameter_") and isinstance(schema, dict):
                pname = change["detail"].split("'")[1] if "'" in change["detail"] else ""
                if pname and pname in (schema.get("properties") or {}):
                    affected_tools.append({"tool": tool["name"], "change": change["type"],
                                           "endpoint": change["endpoint"]})

    # Deduplicate affected tools
    seen: set[tuple[tuple[str, Any], ...]] = set()
    unique_tools = []
    for item in affected_tools:
        signature: tuple[tuple[str, Any], ...] = tuple(sorted(item.items()))
        if signature not in seen:
            seen.add(signature)
            unique_tools.append(item)
    affected_tools = unique_tools

    regression_cases = []
    for idx, change in enumerate(changes, 1):
        if change["type"] == "info":
            continue
        regression_cases.append({
            "test_key": f"DRIFT-{idx:03d}",
            "title": f"Regression: {change['type']} on {change['endpoint']}",
            "input_prompt": f"Invoke {change['endpoint']} using the previous Agent tool arguments",
            "expected_status": "NEEDS_REVIEW" if change["severity"] == "critical" else "PASS",
            "category": "regression",
            "severity": change["severity"],
            "source": "drift",
            "validation_status": "pending",
            "detail": change["detail"],
        })

    summary = {
        "baseline_title": base["title"], "baseline_version": base["version"],
        "target_title": target["title"], "target_version": target["version"],
        "total_changes": len(changes),
        "critical": sum(1 for c in changes if c["severity"] == "critical"),
        "high": sum(1 for c in changes if c["severity"] == "high"),
        "medium": sum(1 for c in changes if c["severity"] == "medium"),
        "low": sum(1 for c in changes if c["severity"] == "low"),
        "affected_tool_count": len(affected_tools),
        "regression_case_count": len(regression_cases),
    }
    return {"summary": summary, "changes": changes, "affected_tools": affected_tools,
            "regression_cases": regression_cases}
