cmake_minimum_required(VERSION 3.8)
project(parallelController_RT)

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)
find_package(rclpy REQUIRED)
find_package(std_msgs REQUIRED)

ament_python_install_package(${PROJECT_NAME})

install(PROGRAMS
  parallelController_RT/FK_Visualization.py
  parallelController_RT/fk_publisher.py
  DESTINATION lib/${PROJECT_NAME}
)

ament_package()
