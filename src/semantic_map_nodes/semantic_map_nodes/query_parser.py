from __future__ import annotations

import json
import re
from typing import Any


RELATION_PATTERNS = [
    ("left_of", ["左边", "左侧", "left of", "on the left"]),
    ("right_of", ["右边", "右侧", "right of", "on the right"]),
    ("near", ["附近", "旁边", "靠近", "near", "next to"]),
    ("between", ["中间", "之间", "between"]),
    ("inside", ["里面", "内部", "inside", "in "]),
]

FUNCTION_PATTERNS = {
    "print": ["打印", "复印", "printer", "print"],
    "drink_water": ["喝水", "接水", "茶水", "饮水", "water"],
    "meeting": ["开会", "会议", "讨论", "meeting"],
    "elevator": ["电梯", "elevator", "lift"],
}


def parse_llm_json(text: str) -> dict[str, Any] | None:
    text = text.strip()
    if not text:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
    return data if isinstance(data, dict) else None


def heuristic_parse(text: str) -> dict[str, Any]:
    raw = text.strip()
    lowered = raw.lower()
    relation = "none"
    reference = ""

    for relation_name, patterns in RELATION_PATTERNS:
        for pattern in patterns:
            if pattern in lowered or pattern in raw:
                relation = relation_name
                reference = _extract_reference(raw, pattern)
                break
        if relation != "none":
            break

    waypoints = _extract_waypoints(raw)
    required_functions = [
        name
        for name, patterns in FUNCTION_PATTERNS.items()
        if any(pattern in lowered or pattern in raw for pattern in patterns)
    ]
    target_name = _extract_target(raw, relation, reference, required_functions, waypoints)

    return {
        "intent": "multi_step" if len(waypoints) > 1 else "navigate",
        "target_name": target_name,
        "target_aliases": [],
        "required_functions": required_functions,
        "spatial_relation": relation,
        "reference_object": reference,
        "waypoints": waypoints,
        "min_confidence": 0.6,
    }


def validate_query(data: dict[str, Any], raw_text: str) -> dict[str, Any]:
    allowed_intents = {"navigate", "multi_step", "inspect"}
    allowed_relations = {"none", "left_of", "right_of", "near", "between", "inside"}
    intent = str(data.get("intent") or "navigate")
    relation = str(data.get("spatial_relation") or "none")
    if intent not in allowed_intents:
        intent = "navigate"
    if relation not in allowed_relations:
        relation = "none"

    min_confidence = float(data.get("min_confidence") or data.get("constraints", {}).get("min_confidence") or 0.6)
    min_confidence = max(0.3, min(1.0, min_confidence))

    return {
        "raw_text": raw_text,
        "intent": intent,
        "target_name": str(data.get("target_name") or ""),
        "target_aliases": [str(v) for v in data.get("target_aliases", [])],
        "required_functions": [str(v) for v in data.get("required_functions", [])],
        "spatial_relation": relation,
        "reference_object": str(data.get("reference_object") or ""),
        "waypoints": [str(v) for v in data.get("waypoints", [])],
        "min_confidence": min_confidence,
    }


def _extract_reference(text: str, relation_pattern: str) -> str:
    if relation_pattern not in text:
        return ""
    prefix = text.split(relation_pattern, 1)[0]
    prefix = re.sub(r"^(我要|请|帮我|带我|去|到|导航到|导航去|先)", "", prefix)
    prefix = prefix.strip(" ，,。.")
    candidates = re.split(r"(去|到|在|从)", prefix)
    return candidates[-1].strip(" ，,。.") if candidates else prefix


def _extract_target(
    text: str,
    relation: str,
    reference: str,
    required_functions: list[str],
    waypoints: list[str],
) -> str:
    if waypoints:
        return waypoints[-1]
    if required_functions and not any(word in text for word in ["地方", "位置", "区域"]):
        return ""

    cleaned = re.sub(r"^(我要|请|帮我|带我|导航到|导航去|去|到)", "", text).strip()
    if relation != "none":
        for _, patterns in RELATION_PATTERNS:
            for pattern in patterns:
                if pattern in cleaned:
                    cleaned = cleaned.split(pattern, 1)[-1]
                    break
        if reference:
            cleaned = cleaned.replace(reference, "")
    cleaned = re.sub(r"(的地方|的位置|地方|位置)$", "", cleaned)
    return cleaned.strip(" ，,。.")


def _extract_waypoints(text: str) -> list[str]:
    if "先" not in text and "再" not in text:
        return []
    cleaned = re.sub(r"^(我要|请|帮我|带我)", "", text)
    parts = re.split(r"(?:先去|再去|然后去|,|，)", cleaned)
    waypoints = []
    for part in parts:
        part = re.sub(r"^(先|再|然后|去|到)", "", part).strip(" ，,。.")
        if part:
            waypoints.append(part)
    return waypoints
