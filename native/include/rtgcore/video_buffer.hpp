#pragma once

#include <cstddef>
#include <cstdint>
#include <deque>
#include <mutex>
#include <optional>
#include <vector>

namespace rtgcore {

/**
 * Thread-safe bounded video frame queue. Drops oldest frame when full.
 */
class VideoFrameBuffer {
public:
    explicit VideoFrameBuffer(std::size_t max_frames);

    std::size_t capacity() const noexcept { return max_frames_; }
    std::size_t size() const;
    std::size_t dropped_frames() const;

    /**
     * Push a frame. Returns true if stored without dropping, false if oldest frame was dropped.
     */
    bool push(std::vector<std::uint8_t> frame);

    /**
     * Pop the oldest frame, or std::nullopt if empty.
     */
    std::optional<std::vector<std::uint8_t>> pop();

    void clear();

private:
    const std::size_t max_frames_;
    std::deque<std::vector<std::uint8_t>> queue_;
    std::size_t dropped_ = 0;
    mutable std::mutex mutex_;
};

}  // namespace rtgcore
