cmake_minimum_required(VERSION 3.8)
project(semantic_map_msgs)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(builtin_interfaces REQUIRED)
find_package(geometry_msgs REQUIRED)
find_package(service_msgs REQUIRED)
find_package(std_msgs REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/SemanticQuery.idl"
  "msg/ResolvedGoal.idl"
  "srv/ApplyAnnotation.idl"
  DEPENDENCIES builtin_interfaces geometry_msgs service_msgs std_msgs
)

install(
  DIRECTORY msg srv
  DESTINATION share/${PROJECT_NAME}
  FILES_MATCHING PATTERN "*.msg" PATTERN "*.srv"
)

ament_export_dependencies(rosidl_default_runtime)
ament_package()
