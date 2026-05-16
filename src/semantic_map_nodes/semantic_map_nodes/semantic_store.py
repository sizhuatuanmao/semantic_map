from __future__ import annotations

import json
import math
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_FRAME_ID = "map"


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", "", value.strip().lower())


def nowless_object_id(prefix: str) -> str:
    safe_prefix = re.sub(r"[^a-zA-Z0-9_]+", "_", prefix).strip("_") or "object"
    return f"{safe_prefix}_{uuid.uuid4().hex[:8]}"


def quaternion_from_yaw(yaw: float) -> dict[str, float]:
    half = yaw * 0.5
    return {"x": 0.0, "y": 0.0, "z": math.sin(half), "w": math.cos(half)}


def ensure_pose_dict(pose: dict[str, Any] | None, frame_id: str) -> dict[str, Any]:
    if not pose:
        pose = {}
    position = pose.get("position") or {}
    orientation = pose.get("orientation") or {}
    return {
        "frame_id": pose.get("frame_id", frame_id),
        "position": {
            "x": float(position.get("x", 0.0)),
            "y": float(position.get("y", 0.0)),
            "z": float(position.get("z", 0.0)),
        },
        "orientation": {
            "x": float(orientation.get("x", 0.0)),
            "y": float(orientation.get("y", 0.0)),
            "z": float(orientation.get("z", 0.0)),
            "w": float(orientation.get("w", 1.0)),
        },
    }


@dataclass(frozen=True)
class MatchResult:
    status: str
    objects: list[dict[str, Any]]
    evidence: list[str]
    message: str


class SemanticMapStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data = self._load()

    @property
    def frame_id(self) -> str:
        return str(self.data.get("frame_id") or DEFAULT_FRAME_ID)

    @property
    def objects(self) -> list[dict[str, Any]]:
        objects = self.data.setdefault("objects", [])
        if not isinstance(objects, list):
            raise ValueError("semantic map field 'objects' must be a list")
        return objects

    def reload(self) -> None:
        self.data = self._load()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def add_object(self, obj: dict[str, Any]) -> dict[str, Any]:
        frame_id = self.frame_id
        name = str(obj.get("name") or obj.get("label") or obj.get("instance_name") or "object")
        obj.setdefault("object_id", nowless_object_id(normalize_text(name) or "object"))
        obj.setdefault("type", str(obj.get("label") or "semantic_object"))
        obj.setdefault("name", name)
        obj.setdefault("aliases", [])
        obj.setdefault("functions", [])
        obj.setdefault("relations", [])
        obj.setdefault("navigable", True)
        obj.setdefault("confidence", 1.0)
        obj.setdefault("source", "human_teaching")
        obj["entry_pose"] = ensure_pose_dict(obj.get("entry_pose") or obj.get("center"), frame_id)
        obj["center"] = ensure_pose_dict(obj.get("center") or obj.get("entry_pose"), frame_id)["position"]
        self.objects.append(obj)
        self.save()
        return obj

    def resolve(
        self,
        target_name: str,
        target_aliases: list[str] | None = None,
        required_functions: list[str] | None = None,
        spatial_relation: str = "",
        reference_object: str = "",
        min_confidence: float = 0.6,
    ) -> MatchResult:
        target_terms = [target_name, *(target_aliases or [])]
        function_terms = required_functions or []
        candidates: list[tuple[dict[str, Any], list[str]]] = []

        for obj in self.objects:
            confidence = float(obj.get("confidence", 1.0))
            if confidence < min_confidence:
                continue
            if not bool(obj.get("navigable", True)):
                continue
            evidence = self._match_object(obj, target_terms, function_terms)
            if evidence:
                candidates.append((obj, evidence))

        if spatial_relation and reference_object:
            filtered: list[tuple[dict[str, Any], list[str]]] = []
            ref_ids = self._reference_ids(reference_object)
            for obj, evidence in candidates:
                if self._has_relation(obj, spatial_relation, ref_ids, reference_object):
                    filtered.append((obj, [*evidence, f"relation:{spatial_relation}:{reference_object}"]))
            candidates = filtered

        if not candidates:
            return MatchResult("not_found", [], [], "No semantic object matched the query.")
        if len(candidates) > 1:
            names = ", ".join(str(obj.get("name", obj.get("object_id"))) for obj, _ in candidates[:5])
            return MatchResult("ambiguous", [obj for obj, _ in candidates], [], f"Query matched multiple objects: {names}")

        obj, evidence = candidates[0]
        return MatchResult("resolved", [obj], evidence, "Resolved semantic goal.")

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {
                "map_id": self.path.stem,
                "frame_id": DEFAULT_FRAME_ID,
                "pcd_file": "",
                "objects": [],
            }
        with self.path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("semantic map root must be an object")
        data.setdefault("frame_id", DEFAULT_FRAME_ID)
        data.setdefault("objects", [])
        return data

    def _match_object(
        self,
        obj: dict[str, Any],
        target_terms: list[str],
        function_terms: list[str],
    ) -> list[str]:
        searchable = [
            str(obj.get("name", "")),
            str(obj.get("type", "")),
            str(obj.get("description", "")),
            *[str(v) for v in obj.get("aliases", [])],
        ]
        searchable_norm = [normalize_text(v) for v in searchable if v]
        evidence: list[str] = []

        for term in target_terms:
            term_norm = normalize_text(term)
            if not term_norm:
                continue
            if any(term_norm in candidate or candidate in term_norm for candidate in searchable_norm):
                evidence.append(f"name:{term}")

        object_functions = [normalize_text(str(v)) for v in obj.get("functions", [])]
        for term in function_terms:
            term_norm = normalize_text(term)
            if term_norm and any(term_norm in fn or fn in term_norm for fn in object_functions):
                evidence.append(f"function:{term}")

        return evidence

    def _reference_ids(self, reference_name: str) -> set[str]:
        ref_ids: set[str] = set()
        ref_norm = normalize_text(reference_name)
        for obj in self.objects:
            names = [str(obj.get("name", "")), *[str(v) for v in obj.get("aliases", [])]]
            if any(ref_norm and ref_norm in normalize_text(v) for v in names):
                ref_ids.add(str(obj.get("object_id", "")))
        return ref_ids

    def _has_relation(
        self,
        obj: dict[str, Any],
        relation: str,
        ref_ids: set[str],
        reference_name: str,
    ) -> bool:
        relation_norm = normalize_text(relation)
        reference_norm = normalize_text(reference_name)
        for item in obj.get("relations", []):
            if not isinstance(item, dict):
                continue
            pred = normalize_text(str(item.get("predicate", "")))
            target = normalize_text(str(item.get("object", "")))
            if pred != relation_norm:
                continue
            if str(item.get("object", "")) in ref_ids:
                return True
            if reference_norm and reference_norm in target:
                return True
        return False
