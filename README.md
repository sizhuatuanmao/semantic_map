# Semantic Point Cloud Map for ROS 2 Jazzy

This workspace implements a V0 semantic navigation loop for Ubuntu 24.04 + ROS 2 Jazzy:

```text
user text -> SemanticQuery -> semantic_map.json lookup -> ResolvedGoal -> Nav2 NavigateToPose
```

The original PCD map is kept unchanged. Semantic information is stored in a sidecar JSON file.

## Build

```bash
source /opt/ros/jazzy/setup.bash
/usr/bin/python3.12 /usr/bin/colcon build --symlink-install \
  --cmake-args -DPython3_EXECUTABLE=/usr/bin/python3.12
source install/setup.bash
```

On this machine, `/usr/bin/python3` points to Python 3.13 while ROS 2 Jazzy uses
Python 3.12. Building with plain `colcon build` may generate message bindings
under `lib/python3.13`, which then fail at runtime in `rclpy`.

## Run a Dry-Run Demo

`send_goals:=false` resolves goals without sending them to Nav2.

```bash
ros2 launch semantic_map_nodes semantic_nav.launch.py \
  semantic_map_path:=src/semantic_map_nodes/config/semantic_map.example.json \
  pcd_path:=pointcloud_map.pcd \
  send_goals:=false
```

Publish a user instruction:

```bash
ros2 topic pub --once /semantic_nav/user_goal_text std_msgs/msg/String "{data: '我要去前台左边的会议室'}"
```

Observe:

```bash
ros2 topic echo /semantic_nav/semantic_query
ros2 topic echo /semantic_nav/resolved_goal
ros2 topic echo /semantic_nav/nav2_bridge_status
```

## Send Goals to Nav2

Start your localization, costmaps, and Nav2 stack first, then launch with:

```bash
ros2 launch semantic_map_nodes semantic_nav.launch.py \
  semantic_map_path:=src/semantic_map_nodes/config/semantic_map.example.json \
  pcd_path:=pointcloud_map.pcd \
  send_goals:=true
```

The bridge sends `nav2_msgs/action/NavigateToPose` goals to `/navigate_to_pose`.

## Visual Semantic Annotation UI

V0 includes a browser-based point cloud annotation surface for producing the
sidecar semantic JSON used by the resolver.

After building and sourcing the workspace:

```bash
ros2 run semantic_map_nodes semantic_map_annotator_web --port 8765
```

Open `http://127.0.0.1:8765/annotator.html`, then:

1. Import `pointcloud_map.pcd`.
2. Optionally import `src/semantic_map_nodes/config/semantic_map.example.json`.
3. Use center-point and entry-pose tools to mark objects.
4. Keep the ROS 2 frame set to `map` unless your PCD was generated in a different frame.
5. Export JSON and use it as `semantic_map_path`.

The UI preserves the original PCD. It writes semantic objects in the same
sidecar structure as `semantic_map.example.json`, including `center`,
`entry_pose`, aliases, functions, relations, and navigability.
The exported `entry_pose.frame_id` is what ROS 2 uses for
`ResolvedGoal.goal_pose.header.frame_id`; for a normal Nav2 map this should be
`map`.
