#include "rtgcore/video_buffer.hpp"

#include <stdexcept>

namespace rtgcore {

VideoFrameBuffer::VideoFrameBuffer(std::size_t max_frames) : max_frames_(max_frames) {
    if (max_frames == 0) {
        throw std::invalid_argument("VideoFrameBuffer max_frames must be > 0");
    }
}

std::size_t VideoFrameBuffer::size() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return queue_.size();
}

std::size_t VideoFrameBuffer::dropped_frames() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return dropped_;
}

bool VideoFrameBuffer::push(std::vector<std::uint8_t> frame) {
    std::lock_guard<std::mutex> lock(mutex_);
    bool without_drop = true;
    if (queue_.size() >= max_frames_) {
        queue_.pop_front();
        ++dropped_;
        without_drop = false;
    }
    queue_.push_back(std::move(frame));
    return without_drop;
}

std::optional<std::vector<std::uint8_t>> VideoFrameBuffer::pop() {
    std::lock_guard<std::mutex> lock(mutex_);
    if (queue_.empty()) {
        return std::nullopt;
    }
    auto frame = std::move(queue_.front());
    queue_.pop_front();
    return frame;
}

void VideoFrameBuffer::clear() {
    std::lock_guard<std::mutex> lock(mutex_);
    queue_.clear();
}

}  // namespace rtgcore
