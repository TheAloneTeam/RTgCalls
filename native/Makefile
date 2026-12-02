CXX ?= g++
CC ?= gcc
CXXFLAGS ?= -std=c++17 -O3 -fPIC -Wall -Wextra -Wpedantic -Iinclude
CFLAGS ?= -O2 -Wall -Wextra -Wpedantic -Iinclude
LDFLAGS ?= -pthread

SRCS = src/ring_buffer.cpp src/audio_processor.cpp src/video_buffer.cpp src/c_api.cpp
BUILD_DIR = build

.PHONY: all shared static test clean

all: shared static

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

shared: $(BUILD_DIR)
	$(CXX) $(CXXFLAGS) -shared $(SRCS) $(LDFLAGS) -o $(BUILD_DIR)/librtgcore.so

static: $(BUILD_DIR)
	$(CXX) $(CXXFLAGS) -c src/ring_buffer.cpp -o $(BUILD_DIR)/ring_buffer.o
	$(CXX) $(CXXFLAGS) -c src/audio_processor.cpp -o $(BUILD_DIR)/audio_processor.o
	$(CXX) $(CXXFLAGS) -c src/video_buffer.cpp -o $(BUILD_DIR)/video_buffer.o
	$(CXX) $(CXXFLAGS) -c src/c_api.cpp -o $(BUILD_DIR)/c_api.o
	ar rcs $(BUILD_DIR)/librtgcore.a $(BUILD_DIR)/*.o

test: shared static
	$(CXX) $(CXXFLAGS) tests/test_rtgcore.cpp $(BUILD_DIR)/librtgcore.a $(LDFLAGS) -o $(BUILD_DIR)/test_rtgcore
	./$(BUILD_DIR)/test_rtgcore
	$(CC) $(CFLAGS) tests/test_c_api.c -L$(BUILD_DIR) -lrtgcore -Wl,-rpath,'$$ORIGIN' -o $(BUILD_DIR)/test_c_api
	./$(BUILD_DIR)/test_c_api

clean:
	rm -rf $(BUILD_DIR)
