from __future__ import annotations

from pathlib import Path

import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class PcdLoaderNode(Node):
    def __init__(self) -> None:
        super().__init__("pcd_loader_node")
        self.declare_parameter("pcd_path", "pointcloud_map.pcd")
        self.declare_parameter("publish_period_sec", 5.0)
        self.publisher = self.create_publisher(String, "/semantic_map/pcd_info", 10)
        period = float(self.get_parameter("publish_period_sec").value)
        self.timer = self.create_timer(period, self._publish_info)
        self._info = self._read_pcd_header(Path(str(self.get_parameter("pcd_path").value)))
        self.get_logger().info(self._info)

    def _publish_info(self) -> None:
        msg = String()
        msg.data = self._info
        self.publisher.publish(msg)

    def _read_pcd_header(self, path: Path) -> str:
        if not path.exists():
            return f"PCD file not found: {path}"
        header: list[str] = []
        with path.open("rb") as f:
            for raw_line in f:
                line = raw_line.decode("utf-8", errors="ignore").strip()
                header.append(line)
                if line.startswith("DATA"):
                    break
        fields = _header_value(header, "FIELDS")
        points = _header_value(header, "POINTS")
        data = _header_value(header, "DATA")
        warning = ""
        if data == "binary_compressed":
            warning = " PointCloud2 publishing is not implemented for binary_compressed PCD in V0; use pcl_ros or convert to PLY/ASCII for preview."
        return f"PCD path={path}, fields={fields}, points={points}, data={data}.{warning}"


def _header_value(header: list[str], key: str) -> str:
    for line in header:
        if line.startswith(key):
            return line[len(key) :].strip()
    return ""


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = PcdLoaderNode()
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
