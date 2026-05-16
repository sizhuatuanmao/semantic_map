from __future__ import annotations

import rclpy
from rclpy.node import Node

from semantic_map_msgs.srv import ApplyAnnotation

from .semantic_store import SemanticMapStore


class AnnotationBackendNode(Node):
    def __init__(self) -> None:
        super().__init__("semantic_annotation_backend")
        self.declare_parameter("semantic_map_path", "semantic_map.json")
        self.store = SemanticMapStore(str(self.get_parameter("semantic_map_path").value))
        self.service = self.create_service(
            ApplyAnnotation,
            "/semantic_map/apply_annotation",
            self._apply_annotation,
        )

    def _apply_annotation(self, request: ApplyAnnotation.Request, response: ApplyAnnotation.Response):
        if not request.instance_name.strip() and not request.label.strip():
            response.success = False
            response.object_id = ""
            response.selected_point_count = 0
            response.message = "instance_name or label is required"
            return response

        self.store.reload()
        entry_pose = {
            "frame_id": request.entry_pose.header.frame_id or request.seed_point.header.frame_id or self.store.frame_id,
            "position": {
                "x": request.entry_pose.pose.position.x,
                "y": request.entry_pose.pose.position.y,
                "z": request.entry_pose.pose.position.z,
            },
            "orientation": {
                "x": request.entry_pose.pose.orientation.x,
                "y": request.entry_pose.pose.orientation.y,
                "z": request.entry_pose.pose.orientation.z,
                "w": request.entry_pose.pose.orientation.w or 1.0,
            },
        }
        center = {
            "frame_id": request.seed_point.header.frame_id or self.store.frame_id,
            "position": {
                "x": request.seed_point.point.x,
                "y": request.seed_point.point.y,
                "z": request.seed_point.point.z,
            },
            "orientation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0},
        }

        obj = self.store.add_object(
            {
                "type": request.label or "semantic_object",
                "name": request.instance_name or request.label,
                "aliases": list(request.aliases),
                "description": request.description,
                "functions": list(request.functions),
                "center": center,
                "entry_pose": entry_pose,
                "geometry": {
                    "selection_mode": request.selection_mode or "radius",
                    "radius": float(request.radius),
                },
                "navigable": bool(request.navigable),
            }
        )
        response.success = True
        response.object_id = str(obj["object_id"])
        response.selected_point_count = 1
        response.message = "Annotation saved. V0 stores seed point and entry pose; point-cluster indexing is a V1 task."
        self.get_logger().info(f"Saved semantic object '{obj['name']}' as {obj['object_id']}.")
        return response


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = AnnotationBackendNode()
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
