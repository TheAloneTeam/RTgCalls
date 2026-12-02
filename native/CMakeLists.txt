cmake_minimum_required(VERSION 3.16)
project(RTgCore VERSION 0.1.3 LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_library(rtgcore STATIC
    src/ring_buffer.cpp
    src/audio_processor.cpp
    src/video_buffer.cpp
    src/c_api.cpp
)

add_library(rtgcore_shared SHARED
    src/ring_buffer.cpp
    src/audio_processor.cpp
    src/video_buffer.cpp
    src/c_api.cpp
)
set_target_properties(rtgcore_shared PROPERTIES OUTPUT_NAME rtgcore)
target_compile_definitions(rtgcore PUBLIC RTGCORE_STATIC)
target_compile_definitions(rtgcore_shared PRIVATE RTGCORE_EXPORTS)
if(WIN32)
    set_target_properties(rtgcore PROPERTIES OUTPUT_NAME rtgcore_static)
endif()

target_include_directories(rtgcore PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)
target_include_directories(rtgcore_shared PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)

if(MSVC)
    target_compile_options(rtgcore PRIVATE /W4 /O2)
    target_compile_options(rtgcore_shared PRIVATE /W4 /O2)
else()
    target_compile_options(rtgcore PRIVATE -Wall -Wextra -Wpedantic -O3)
    target_compile_options(rtgcore_shared PRIVATE -Wall -Wextra -Wpedantic -O3)
endif()

enable_testing()
add_executable(test_rtgcore tests/test_rtgcore.cpp)
target_link_libraries(test_rtgcore PRIVATE rtgcore)
add_test(NAME RTgCoreUnitTests COMMAND test_rtgcore)

add_executable(test_c_api tests/test_c_api.c)
target_link_libraries(test_c_api PRIVATE rtgcore_shared)
add_test(NAME RTgCoreCAPITests COMMAND test_c_api)
