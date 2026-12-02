cmake_minimum_required(VERSION 3.16)
project(RTgCore VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_library(rtgcore STATIC
    src/ring_buffer.cpp
    src/audio_processor.cpp
    src/video_buffer.cpp
    src/c_api.cpp
)

target_include_directories(rtgcore PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)

if(MSVC)
    target_compile_options(rtgcore PRIVATE /W4 /O2)
else()
    target_compile_options(rtgcore PRIVATE -Wall -Wextra -Wpedantic -O3)
endif()

enable_testing()
add_executable(test_rtgcore tests/test_rtgcore.cpp)
target_link_libraries(test_rtgcore PRIVATE rtgcore)
add_test(NAME RTgCoreUnitTests COMMAND test_rtgcore)
