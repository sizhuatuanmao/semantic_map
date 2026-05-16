# src 文件功能说明

本文档说明当前 `src/` 目录下 ROS2 语义点云地图程序的文件职责、模块关系和运行链路。项目当前包含两个 ROS2 包：

- `semantic_map_msgs`：自定义消息与服务接口包。
- `semantic_map_nodes`：语义地图读写、自然语言解析、目标解析、Nav2 桥接等 Python 节点包。

## 1. 总体功能

本项目实现的是一个 ROS2 Jazzy 下的“语义地图到导航 goal”最小闭环：

```text
用户自然语言目标
  -> /semantic_nav/user_goal_text
  -> llm_grounding_node
  -> /semantic_nav/semantic_query
  -> resolver_node
  -> /semantic_nav/resolved_goal
  -> nav2_goal_bridge
  -> /navigate_to_pose
```

语义地图本身以 JSON 文件保存，例如 `semantic_map.example.json`。其中每个语义对象包含名称、别名、功能、空间关系、中心点、入口位姿和可导航性。系统不会让大模型直接控制机器人，而是让大模型或启发式解析器只输出结构化查询，再由 `resolver_node` 在语义地图中查找真实存在的对象，最后才生成 Nav2 可执行目标。

## 2. 目录结构

```text
src/
  semantic_map_msgs/
    CMakeLists.txt
    package.xml
    msg/
      SemanticQuery.msg
      ResolvedGoal.msg
      *.idl
    srv/
      ApplyAnnotation.srv
      *.idl
  semantic_map_nodes/
    package.xml
    setup.py
    setup.cfg
    resource/
      semantic_map_nodes
    config/
      semantic_map.example.json
    launch/
      semantic_nav.launch.py
    semantic_map_nodes/
      __init__.py
      semantic_store.py
      query_parser.py
      llm_grounding_node.py
      resolver_node.py
      nav2_goal_bridge.py
      pcd_loader_node.py
      annotation_backend_node.py
      __pycache__/
```

其中 `__pycache__/` 是 Python 运行后自动生成的缓存目录，不属于源码逻辑。

## 3. semantic_map_msgs 接口包

### `semantic_map_msgs/package.xml`

ROS2 接口包的元信息文件，声明包名、版本、许可证和依赖。关键依赖包括：

- `rosidl_default_generators`：用于从 `.msg` / `.srv` 生成 ROS2 接口代码。
- `geometry_msgs`：用于 `PointStamped`、`PoseStamped` 等几何消息。
- `std_msgs`：用于 `Header` 等标准消息。
- `rosidl_default_runtime`：运行时使用生成后的接口。

### `semantic_map_msgs/CMakeLists.txt`

接口生成配置文件。它通过 `rosidl_generate_interfaces()` 注册三个接口：

- `msg/SemanticQuery.msg`
- `msg/ResolvedGoal.msg`
- `srv/ApplyAnnotation.srv`

该文件决定 `colcon build` 时会自动生成 Python/C++ 可用的消息与服务类型。

### `semantic_map_msgs/msg/SemanticQuery.msg`

语义查询消息。它表示“用户想去哪”的结构化结果，是 LLM 或启发式解析器输出给语义目标解析节点的中间格式。

字段含义：

| 字段 | 含义 |
|------|------|
| `raw_text` | 用户原始自然语言输入 |
| `intent` | 意图类型，如 `navigate`、`multi_step`、`inspect` |
| `target_name` | 目标名称，如“会议室” |
| `target_aliases` | 目标别名，如 `meeting room` |
| `required_functions` | 功能需求，如 `print`、`drink_water` |
| `spatial_relation` | 空间关系，如 `left_of`、`near` |
| `reference_object` | 空间关系参考物，如“前台” |
| `waypoints` | 多目标任务中的目标序列 |
| `min_confidence` | 语义地图匹配的最低置信度 |

这个消息的设计重点是让大模型输出变得可校验、可追踪，而不是让大模型直接发布 Nav2 目标。

### `semantic_map_msgs/msg/ResolvedGoal.msg`

语义目标解析结果消息。`resolver_node` 发布该消息，`nav2_goal_bridge` 订阅该消息。

字段含义：

| 字段 | 含义 |
|------|------|
| `header` | 时间戳和坐标系，通常为 `map` |
| `query_text` | 原始查询文本 |
| `target_object_id` | 命中的语义对象 ID |
| `target_name` | 命中的语义对象名称 |
| `confidence` | 语义对象置信度 |
| `goal_pose` | 发送给 Nav2 的目标位姿 |
| `evidence` | 命中依据，如名称、功能、空间关系 |
| `status` | 解析状态：`resolved`、`ambiguous`、`not_found` 等 |
| `message` | 对状态的解释信息 |

`nav2_goal_bridge` 只会在 `status == "resolved"` 时发送导航目标。

### `semantic_map_msgs/srv/ApplyAnnotation.srv`

人工语义标注服务。它用于把 RViz 点击点、人工输入的标签、别名、功能、入口位姿等保存进语义地图。

请求字段主要包括：

- `seed_point`：RViz 中点击的语义对象中心或代表点。
- `label`：对象类别，如 `room`、`device`。
- `instance_name`：实例名称，如“会议室A”。
- `aliases`：别名列表，用于自然语言检索。
- `description`：自然语言描述。
- `functions`：功能标签，如 `meeting`、`print`。
- `radius` / `selection_mode`：预留给点云区域选取。
- `navigable`：是否可作为导航目标。
- `entry_pose`：真正给机器人导航的入口点。

响应字段包括是否成功、生成的 `object_id`、选中点数和说明信息。

### `.idl` 文件

`msg/*.idl` 和 `srv/*.idl` 是接口定义文件。当前仓库里已经存在这些文件，它们与 `.msg` / `.srv` 表达的是同一类 ROS2 接口信息。通常开发时主要维护 `.msg` 和 `.srv`，`.idl` 可视为底层接口描述或生成产物的一部分。

## 4. semantic_map_nodes 节点包

### `semantic_map_nodes/package.xml`

Python 节点包的 ROS2 元信息文件，声明运行依赖：

- `rclpy`：Python ROS2 客户端库。
- `semantic_map_msgs`：本项目自定义接口。
- `geometry_msgs`、`sensor_msgs`、`std_msgs`、`visualization_msgs`：ROS2 标准消息。
- `nav2_msgs`：Nav2 action 接口。

### `semantic_map_nodes/setup.py`

Python 包安装配置。核心作用是声明可执行节点入口：

| 命令 | 对应 Python 文件 |
|------|------------------|
| `annotation_backend_node` | `annotation_backend_node.py` |
| `llm_grounding_node` | `llm_grounding_node.py` |
| `nav2_goal_bridge` | `nav2_goal_bridge.py` |
| `pcd_loader_node` | `pcd_loader_node.py` |
| `resolver_node` | `resolver_node.py` |

构建后可以通过 `ros2 run semantic_map_nodes <executable>` 启动这些节点。

### `semantic_map_nodes/setup.cfg`

指定 Python 节点脚本安装路径，让 ROS2 能在 `install/` 目录中找到可执行入口。

### `semantic_map_nodes/resource/semantic_map_nodes`

ament Python 包索引文件。它通常是一个空文件，但必须存在，用于让 ROS2 的包索引系统识别该 Python 包。

### `semantic_map_nodes/semantic_map_nodes/__init__.py`

Python 包初始化文件。当前只包含包说明字符串，作用是让 `semantic_map_nodes/semantic_map_nodes` 成为可导入的 Python 模块。

## 5. 核心 Python 文件

### `semantic_store.py`

这是语义地图的数据层，负责读写 `semantic_map.json`，并提供语义对象匹配能力。

主要内容：

- `normalize_text()`：去除空白并转小写，用于中英文混合匹配。
- `nowless_object_id()`：根据对象名称生成稳定前缀加随机后缀的 `object_id`。
- `quaternion_from_yaw()`：根据 yaw 角生成四元数，目前是工具函数。
- `ensure_pose_dict()`：把输入 pose 规范化为包含 `frame_id`、`position`、`orientation` 的字典。
- `MatchResult`：语义匹配结果数据类，包含状态、对象列表、证据和说明。
- `SemanticMapStore`：核心存储类。

`SemanticMapStore` 的关键方法：

| 方法 | 功能 |
|------|------|
| `_load()` | 从 JSON 加载语义地图；文件不存在时创建空结构 |
| `save()` | 保存语义地图到磁盘 |
| `reload()` | 重新从磁盘读取，避免节点长期使用旧数据 |
| `add_object()` | 添加一个人工标注对象，并补齐默认字段 |
| `resolve()` | 根据目标名称、别名、功能、空间关系和置信度查找对象 |
| `_match_object()` | 判断单个对象是否匹配名称/别名/功能 |
| `_reference_ids()` | 根据参考物名称找到其对象 ID |
| `_has_relation()` | 判断对象是否满足指定空间关系 |

它是整个系统里最像“语义地图数据库”的部分。其他节点不直接手写 JSON 查找逻辑，而是通过这个类完成保存和检索。

### `query_parser.py`

这是自然语言到结构化查询的解析工具文件，供 `llm_grounding_node.py` 调用。

主要内容：

- `RELATION_PATTERNS`：空间关系词表，如“左边”“右边”“附近”“之间”。
- `FUNCTION_PATTERNS`：功能词表，如“打印”“喝水”“开会”“电梯”。
- `parse_llm_json()`：从 LLM 返回文本中提取 JSON。
- `heuristic_parse()`：当没有 LLM 或 LLM 调用失败时，用规则解析中文/英文目标。
- `validate_query()`：把解析结果规范化，并限制 `intent`、`spatial_relation`、`min_confidence` 等字段。

辅助函数：

- `_extract_reference()`：从“前台左边的会议室”中提取参考物“前台”。
- `_extract_target()`：提取目标名，如“会议室”。
- `_extract_waypoints()`：提取“先去茶水间，再去电梯口”这类多目标序列。

这个文件的意义是提供“无 LLM 也能跑”的 V0 能力。后续接本地大模型或 HTTP LLM 服务时，也仍然需要 `validate_query()` 做安全校验。

### `llm_grounding_node.py`

这是语言理解节点，节点名为 `llm_grounding_node`。

订阅：

```text
/semantic_nav/user_goal_text
std_msgs/msg/String
```

发布：

```text
/semantic_nav/semantic_query
semantic_map_msgs/msg/SemanticQuery
```

工作流程：

1. 收到用户输入文本。
2. 如果配置了 `llm_endpoint`，向 HTTP LLM 服务发送 `{"text": raw_text}`。
3. 尝试用 `parse_llm_json()` 解析 LLM 返回。
4. 如果未配置 LLM 或调用失败，则使用 `heuristic_parse()`。
5. 用 `validate_query()` 统一字段和白名单。
6. 发布 `SemanticQuery`。

重要参数：

| 参数 | 默认值 | 含义 |
|------|--------|------|
| `llm_endpoint` | 空字符串 | LLM HTTP 服务地址，空则使用规则解析 |
| `llm_timeout_sec` | `8.0` | LLM 请求超时时间 |

### `resolver_node.py`

这是语义目标解析节点，节点名为 `semantic_goal_resolver`。

订阅：

```text
/semantic_nav/semantic_query
semantic_map_msgs/msg/SemanticQuery
```

发布：

```text
/semantic_nav/resolved_goal
semantic_map_msgs/msg/ResolvedGoal
```

工作流程：

1. 每次收到 `SemanticQuery` 时重新加载 `semantic_map.json`。
2. 调用 `SemanticMapStore.resolve()` 查找语义对象。
3. 如果没有命中，输出 `status = not_found`。
4. 如果命中多个，输出 `status = ambiguous`。
5. 如果唯一命中，读取对象的 `entry_pose`，转换为 `PoseStamped`。
6. 发布 `ResolvedGoal`。

关键设计：

- 优先使用语义对象的 `entry_pose` 作为导航 goal，而不是对象中心点。
- `frame_id` 使用语义地图的坐标系，默认为 `map`。
- 它是防止 LLM 幻觉进入机器人控制链路的关键关卡。

### `nav2_goal_bridge.py`

这是语义目标到 Nav2 的桥接节点，节点名为 `semantic_nav2_goal_bridge`。

订阅：

```text
/semantic_nav/resolved_goal
semantic_map_msgs/msg/ResolvedGoal
```

发布：

```text
/semantic_nav/nav2_bridge_status
std_msgs/msg/String
```

Action 客户端：

```text
/navigate_to_pose
nav2_msgs/action/NavigateToPose
```

工作流程：

1. 收到 `ResolvedGoal`。
2. 如果 `status != "resolved"`，不发送 Nav2 goal，并发布跳过原因。
3. 如果参数 `send_goals` 为 `false`，进入 dry-run，只发布状态，不真的导航。
4. 如果允许发送，则等待 Nav2 action server。
5. 构造 `NavigateToPose.Goal`，填入 `goal_pose`。
6. 异步发送 goal，并在接受/拒绝/完成时发布状态。

重要参数：

| 参数 | 默认值 | 含义 |
|------|--------|------|
| `send_goals` | `True` | 是否真的向 Nav2 发送目标 |
| `nav2_action_name` | `/navigate_to_pose` | Nav2 action 名称 |

`semantic_nav.launch.py` 中默认把 `send_goals` 设为 `false`，这很适合调试，避免一启动就让机器人移动。

### `pcd_loader_node.py`

这是 PCD 地图信息节点，节点名为 `pcd_loader_node`。

发布：

```text
/semantic_map/pcd_info
std_msgs/msg/String
```

工作流程：

1. 读取参数 `pcd_path`。
2. 打开 PCD 文件，只读取文件头。
3. 提取 `FIELDS`、`POINTS`、`DATA` 等信息。
4. 定时发布点云文件信息。

当前限制：

- V0 只发布 PCD 文件头信息，不发布真正的 `sensor_msgs/PointCloud2`。
- 如果 PCD 是 `binary_compressed`，会提示当前版本未实现直接发布，需要后续使用 `pcl_ros` 或转换为 PLY/ASCII 做预览。

这个节点主要用于确认地图文件是否存在、字段是什么、点数多少，以及提醒当前点云预览能力的边界。

### `annotation_backend_node.py`

这是人工语义标注后端节点，节点名为 `semantic_annotation_backend`。

提供服务：

```text
/semantic_map/apply_annotation
semantic_map_msgs/srv/ApplyAnnotation
```

工作流程：

1. 接收一次人工标注请求。
2. 校验 `instance_name` 或 `label` 至少有一个非空。
3. 从请求中读取 `seed_point` 作为对象中心。
4. 从请求中读取 `entry_pose` 作为导航入口点。
5. 组装语义对象，包括名称、别名、描述、功能、几何选择方式、是否可导航。
6. 调用 `SemanticMapStore.add_object()` 保存到语义地图 JSON。
7. 返回生成的 `object_id`。

当前限制：

- V0 只保存点击种子点和入口位姿。
- `selected_point_count` 固定为 `1`。
- 半径选点、聚类、点级索引保存属于 V1 功能。

## 6. 配置与启动文件

### `config/semantic_map.example.json`

示例语义地图文件，包含三个对象：

- `front_desk_001`：前台。
- `room_meeting_001`：会议室A，关系为 `left_of front_desk_001`。
- `printer_001`：打印机，功能为 `print`。

这个文件可以用于测试以下目标：

```text
我要去前台左边的会议室
我要去能打印的地方
```

其中第一个应命中 `room_meeting_001`，第二个应命中 `printer_001`。

### `launch/semantic_nav.launch.py`

一键启动 V0 语义导航闭环的 launch 文件。

启动节点包括：

- `pcd_loader_node`
- `annotation_backend_node`
- `llm_grounding_node`
- `resolver_node`
- `nav2_goal_bridge`

Launch 参数：

| 参数 | 默认值 | 含义 |
|------|--------|------|
| `semantic_map_path` | `semantic_map.json` | 语义地图 JSON 路径 |
| `pcd_path` | `pointcloud_map.pcd` | PCD 点云地图路径 |
| `send_goals` | `false` | 是否真的向 Nav2 发送目标 |
| `llm_endpoint` | 空字符串 | LLM HTTP 服务地址 |

默认 `send_goals=false`，因此初次运行时不会真的驱动 Nav2，只会完成解析和状态发布。

## 7. 典型运行方式

构建：

```bash
colcon build --symlink-install
source install/setup.bash
```

使用示例语义地图启动：

```bash
ros2 launch semantic_map_nodes semantic_nav.launch.py \
  semantic_map_path:=src/semantic_map_nodes/config/semantic_map.example.json \
  pcd_path:=pointcloud_map.pcd \
  send_goals:=false
```

发布用户目标：

```bash
ros2 topic pub --once /semantic_nav/user_goal_text std_msgs/msg/String \
  "{data: '我要去前台左边的会议室'}"
```

查看解析结果：

```bash
ros2 topic echo /semantic_nav/resolved_goal
```

查看 Nav2 桥接状态：

```bash
ros2 topic echo /semantic_nav/nav2_bridge_status
```

如果已经启动 Nav2 并确认定位、地图、代价地图正常，可以把 `send_goals:=true`，此时 `nav2_goal_bridge` 会把 resolved 的 `goal_pose` 发送到 `/navigate_to_pose`。

## 8. 文件之间的关系

```text
query_parser.py
  -> 被 llm_grounding_node.py 调用

semantic_store.py
  -> 被 annotation_backend_node.py 调用，用于保存语义对象
  -> 被 resolver_node.py 调用，用于查询语义对象

llm_grounding_node.py
  -> 发布 SemanticQuery
  -> 被 resolver_node.py 消费

resolver_node.py
  -> 发布 ResolvedGoal
  -> 被 nav2_goal_bridge.py 消费

nav2_goal_bridge.py
  -> 调用 Nav2 NavigateToPose action

pcd_loader_node.py
  -> 独立发布 PCD 信息，用于确认点云地图状态

semantic_map.example.json
  -> 被 semantic_store.py 读取
```

## 9. 当前版本边界

当前 `src/` 实现的是 V0 最小闭环，已经具备：

- 自然语言目标输入。
- LLM HTTP 接口预留。
- 无 LLM 时的启发式解析。
- 语义地图 JSON 读写。
- 人工标注服务。
- 语义对象检索。
- Nav2 `NavigateToPose` 桥接。

暂未实现：

- 真正发布完整 `PointCloud2` 点云。
- RViz 自定义标注面板。
- 点云半径检索、聚类、点级标签数组。
- 多目标 `NavigateThroughPoses`。
- RAG/向量数据库语义检索。
- Nav2 costmap 可达性检查。

因此，这一版适合验证论文/项目中的核心链路：“自然语言目标 -> 语义地图 grounding -> ROS2/Nav2 goal”。后续增强应优先补齐点云可视化、RViz 标注交互和可达性检查。
  http://127.0.0.1:8765/annotator.html
