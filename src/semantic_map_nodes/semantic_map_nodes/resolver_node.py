from __future__ import annotations

import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node

from semantic_map_msgs.msg import ResolvedGoal, SemanticQuery

from .semantic_store import SemanticMapStore


class ResolverNode(Node):
    def __init__(self) -> None:
        super().__init__("semantic_goal_resolver")
        self.declare_parameter("semantic_map_path", "semantic_map.json")
        self.store = SemanticMapStore(str(self.get_parameter("semantic_map_path").value))
        self.subscription = self.create_subscription(
            SemanticQuery,
            "/semantic_nav/semantic_query",
            self._on_query,
            10,
        )
        self.publisher = self.create_publisher(ResolvedGoal, "/semantic_nav/resolved_goal", 10)

    def _on_query(self, query: SemanticQuery) -> None:
        self.store.reload()
        result = self.store.resolve(
            target_name=query.target_name,
            target_aliases=list(query.target_aliases),
            required_functions=list(query.required_functions),
            spatial_relation=query.spatial_relation,
            reference_object=query.reference_object,
            min_confidence=float(query.min_confidence or 0.6),
        )

        msg = ResolvedGoal()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = self.store.frame_id
        msg.query_text = query.raw_text
        msg.status = result.status
        msg.message = result.message
        msg.evidence = result.evidence

        if result.objects:
            obj = result.objects[0]
            msg.target_object_id = str(obj.get("object_id", ""))
            msg.target_name = str(obj.get("name", ""))
            msg.confidence = float(obj.get("confidence", 1.0))
            msg.goal_pose = self._pose_from_object(obj)

        self.publisher.publish(msg)
        self.get_logger().info(
            f"Resolved query status='{msg.status}', target='{msg.target_name}', message='{msg.message}'"
        )

    def _pose_from_object(self, obj: dict) -> PoseStamped:
        pose_data = obj.get("entry_pose") or {}
        position = pose_data.get("position") or obj.get("center") or {}
        orientation = pose_data.get("orientation") or {}
        pose = PoseStamped()
        pose.header.stamp = self.get_clock().now().to_msg()
        pose.header.frame_id = str(pose_data.get("frame_id") or self.store.frame_id)
        pose.pose.position.x = float(position.get("x", 0.0))
        pose.pose.position.y = float(position.get("y", 0.0))
        pose.pose.position.z = float(position.get("z", 0.0))
        pose.pose.orientation.x = float(orientation.get("x", 0.0))
        pose.pose.orientation.y = float(orientation.get("y", 0.0))
        pose.pose.orientation.z = float(orientation.get("z", 0.0))
        pose.pose.orientation.w = float(orientation.get("w", 1.0))
        return pose


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = ResolverNode()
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
