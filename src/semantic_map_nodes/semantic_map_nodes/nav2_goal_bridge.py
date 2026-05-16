from __future__ import annotations

import rclpy
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.node import Node
from std_msgs.msg import String

from semantic_map_msgs.msg import ResolvedGoal


class Nav2GoalBridge(Node):
    def __init__(self) -> None:
        super().__init__("semantic_nav2_goal_bridge")
        self.declare_parameter("send_goals", True)
        self.declare_parameter("nav2_action_name", "/navigate_to_pose")
        action_name = str(self.get_parameter("nav2_action_name").value)
        self.client = ActionClient(self, NavigateToPose, action_name)
        self.subscription = self.create_subscription(
            ResolvedGoal,
            "/semantic_nav/resolved_goal",
            self._on_resolved_goal,
            10,
        )
        self.status_pub = self.create_publisher(String, "/semantic_nav/nav2_bridge_status", 10)

    def _on_resolved_goal(self, msg: ResolvedGoal) -> None:
        if msg.status != "resolved":
            self._publish_status(f"skip:{msg.status}:{msg.message}")
            self.get_logger().warn(f"Did not send Nav2 goal because status is '{msg.status}'.")
            return
        if not bool(self.get_parameter("send_goals").value):
            self._publish_status(f"dry_run:{msg.target_name}")
            self.get_logger().info("Dry run enabled; resolved goal was not sent to Nav2.")
            return

        goal = NavigateToPose.Goal()
        goal.pose = msg.goal_pose
        goal.behavior_tree = ""
        self.get_logger().info(
            f"Waiting for Nav2 action server and sending goal for '{msg.target_name}' "
            f"at ({goal.pose.pose.position.x:.2f}, {goal.pose.pose.position.y:.2f})."
        )
        if not self.client.wait_for_server(timeout_sec=2.0):
            self._publish_status("error:nav2_action_unavailable")
            self.get_logger().error("Nav2 NavigateToPose action server is unavailable.")
            return
        future = self.client.send_goal_async(goal)
        future.add_done_callback(self._on_goal_response)

    def _on_goal_response(self, future) -> None:
        goal_handle = future.result()
        if not goal_handle.accepted:
            self._publish_status("rejected")
            self.get_logger().warn("Nav2 rejected semantic goal.")
            return
        self._publish_status("accepted")
        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(self._on_result)

    def _on_result(self, future) -> None:
        result = future.result()
        self._publish_status(f"result:{result.status}")
        self.get_logger().info(f"Nav2 goal finished with status {result.status}.")

    def _publish_status(self, text: str) -> None:
        msg = String()
        msg.data = text
        self.status_pub.publish(msg)


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = Nav2GoalBridge()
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
