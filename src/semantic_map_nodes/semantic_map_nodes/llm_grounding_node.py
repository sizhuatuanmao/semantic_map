from __future__ import annotations

import json
import urllib.error
import urllib.request

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

from semantic_map_msgs.msg import SemanticQuery

from .query_parser import heuristic_parse, parse_llm_json, validate_query


class LlmGroundingNode(Node):
    def __init__(self) -> None:
        super().__init__("llm_grounding_node")
        self.declare_parameter("llm_endpoint", "")
        self.declare_parameter("llm_timeout_sec", 8.0)
        self.subscription = self.create_subscription(
            String,
            "/semantic_nav/user_goal_text",
            self._on_user_goal_text,
            10,
        )
        self.publisher = self.create_publisher(SemanticQuery, "/semantic_nav/semantic_query", 10)

    def _on_user_goal_text(self, msg: String) -> None:
        raw_text = msg.data.strip()
        if not raw_text:
            self.get_logger().warn("Ignored empty user goal text.")
            return

        parsed = self._call_llm(raw_text)
        if parsed is None:
            parsed = heuristic_parse(raw_text)
        query_data = validate_query(parsed, raw_text)

        query = SemanticQuery()
        query.raw_text = query_data["raw_text"]
        query.intent = query_data["intent"]
        query.target_name = query_data["target_name"]
        query.target_aliases = query_data["target_aliases"]
        query.required_functions = query_data["required_functions"]
        query.spatial_relation = query_data["spatial_relation"]
        query.reference_object = query_data["reference_object"]
        query.waypoints = query_data["waypoints"]
        query.min_confidence = query_data["min_confidence"]
        self.publisher.publish(query)
        self.get_logger().info(
            f"Published semantic query: target='{query.target_name}', "
            f"relation='{query.spatial_relation}', reference='{query.reference_object}'"
        )

    def _call_llm(self, raw_text: str) -> dict | None:
        endpoint = str(self.get_parameter("llm_endpoint").value or "").strip()
        if not endpoint:
            return None
        payload = json.dumps({"text": raw_text}, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            endpoint,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        timeout = float(self.get_parameter("llm_timeout_sec").value)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError) as exc:
            self.get_logger().warn(f"LLM endpoint failed, falling back to heuristic parser: {exc}")
            return None
        return parse_llm_json(body)


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = LlmGroundingNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
