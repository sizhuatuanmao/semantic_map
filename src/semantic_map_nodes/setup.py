from setuptools import find_packages, setup

package_name = "semantic_map_nodes"

setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{package_name}"]),
        (f"share/{package_name}", ["package.xml"]),
        (f"share/{package_name}/launch", ["launch/semantic_nav.launch.py"]),
        (f"share/{package_name}/config", ["config/semantic_map.example.json"]),
        (
            f"share/{package_name}/web",
            ["web/annotator.html", "web/styles.css", "web/app.js"],
        ),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="semantics_map",
    maintainer_email="user@example.com",
    description="Semantic point cloud map grounding and Nav2 bridge nodes.",
    license="Apache-2.0",
    entry_points={
        "console_scripts": [
            "annotation_backend_node = semantic_map_nodes.annotation_backend_node:main",
            "semantic_map_annotator_web = semantic_map_nodes.annotator_web_server:main",
            "llm_grounding_node = semantic_map_nodes.llm_grounding_node:main",
            "nav2_goal_bridge = semantic_map_nodes.nav2_goal_bridge:main",
            "pcd_loader_node = semantic_map_nodes.pcd_loader_node:main",
            "resolver_node = semantic_map_nodes.resolver_node:main",
        ],
    },
)
