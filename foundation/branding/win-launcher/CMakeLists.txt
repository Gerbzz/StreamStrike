cmake_minimum_required(VERSION 3.28)
project(StreamStrikeWinLauncher LANGUAGES CXX)

if(NOT WIN32)
  message(FATAL_ERROR "StreamStrikeWinLauncher targets Windows only")
endif()

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

set(STREAMSTRIKE_ICO_PATH "${CMAKE_CURRENT_SOURCE_DIR}/../../../assets/branding/StreamStrike.ico")
if(NOT EXISTS "${STREAMSTRIKE_ICO_PATH}")
  message(FATAL_ERROR "Missing StreamStrike.ico at ${STREAMSTRIKE_ICO_PATH}")
endif()
file(TO_CMAKE_PATH "${STREAMSTRIKE_ICO_PATH}" STREAMSTRIKE_ICO_CMAKE_PATH)

set(STREAMSTRIKE_VERSION_MAJOR 33 CACHE STRING "Major version")
set(STREAMSTRIKE_VERSION_MINOR 0 CACHE STRING "Minor version")
set(STREAMSTRIKE_VERSION_PATCH 3 CACHE STRING "Patch version")
set(STREAMSTRIKE_VERSION_STR "${STREAMSTRIKE_VERSION_MAJOR}.${STREAMSTRIKE_VERSION_MINOR}.${STREAMSTRIKE_VERSION_PATCH}-streamstrike" CACHE STRING "Display version string")

configure_file(
  "${CMAKE_CURRENT_SOURCE_DIR}/StreamStrikeLauncher.rc.in"
  "${CMAKE_CURRENT_BINARY_DIR}/StreamStrikeLauncher.rc"
  @ONLY
)

add_executable(
  StreamStrikeLauncher WIN32
  StreamStrikeLauncher.cpp
  "${CMAKE_CURRENT_BINARY_DIR}/StreamStrikeLauncher.rc"
)

set_target_properties(
  StreamStrikeLauncher
  PROPERTIES
    OUTPUT_NAME "StreamStrike"
)

if(MSVC)
  target_compile_options(StreamStrikeLauncher PRIVATE /W4 /WX /utf-8)
  target_compile_definitions(StreamStrikeLauncher PRIVATE UNICODE _UNICODE WIN32_LEAN_AND_MEAN)
  target_link_libraries(StreamStrikeLauncher PRIVATE shell32 user32)
endif()
