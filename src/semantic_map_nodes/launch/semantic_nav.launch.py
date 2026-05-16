from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    semantic_map_path = LaunchConfiguration("semantic_map_path")
    pcd_path = LaunchConfiguration("pcd_path")
    send_goals = LaunchConfiguration("send_goals")
    llm_endpoint = LaunchConfiguration("llm_endpoint")

    return LaunchDescription(
        [
            DeclareLaunchArgument("semantic_map_path", default_value="semantic_map.json"),
            DeclareLaunchArgument("pcd_path", default_value="pointcloud_map.pcd"),
            DeclareLaunchArgument("send_goals", default_value="false"),
            DeclareLaunchArgument("llm_endpoint", default_value=""),
            Node(
                package="semantic_map_nodes",
                executable="pcd_loader_node",
                name="pcd_loader_node",
                parameters=[{"pcd_path": pcd_path}],
            ),
            Node(
                package="semantic_map_nodes",
                executable="annotation_backend_node",
                name="semantic_annotation_backend",
                parameters=[{"semantic_map_path": semantic_map_path}],
            ),
            Node(
                package="semantic_map_nodes",
                executable="llm_grounding_node",
                name="llm_grounding_node",
                parameters=[{"llm_endpoint": llm_endpoint}],
            ),
            Node(
                package="semantic_map_nodes",
                executable="resolver_node",
                name="semantic_goal_resolver",
                parameters=[{"semantic_map_path": semantic_map_path}],
            ),
            Node(
                package="semantic_map_nodes",
                executable="nav2_goal_bridge",
                name="semantic_nav2_goal_bridge",
                parameters=[{"send_goals": send_goals}],
            ),
        ]
    )
