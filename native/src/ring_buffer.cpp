#include "rtgcore/ring_buffer.hpp"

#include <algorithm>
#include <cstring>
#include <stdexcept>

namespace rtgcore {

RingBuffer::RingBuffer(std::size_t capacity)
    : capacity_(capacity), buffer_(capacity) {
    if (capacity == 0) {
        throw std::invalid_argument("RingBuffer capacity must be > 0");
    }
}

std::size_t RingBuffer::size() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return count_;
}

std::size_t RingBuffer::free_space() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return capacity_ - count_;
}

std::size_t RingBuffer::write(const std::uint8_t* data, std::size_t len) {
    if (data == nullptr || len == 0) {
        return 0;
    }
    std::lock_guard<std::mutex> lock(mutex_);
    const std::size_t writable = std::min(len, capacity_ - count_);
    if (writable == 0) {
        return 0;
    }

    const std::size_t first_chunk = std::min(writable, capacity_ - tail_);
    std::memcpy(buffer_.data() + tail_, data, first_chunk);
    const std::size_t second_chunk = writable - first_chunk;
    if (second_chunk > 0) {
        std::memcpy(buffer_.data(), data + first_chunk, second_chunk);
    }

    tail_ = (tail_ + writable) % capacity_;
    count_ += writable;
    return writable;
}

std::size_t RingBuffer::read(std::uint8_t* out, std::size_t len) {
    if (out == nullptr || len == 0) {
        return 0;
    }
    std::lock_guard<std::mutex> lock(mutex_);
    const std::size_t readable = std::min(len, count_);
    if (readable == 0) {
        return 0;
    }

    const std::size_t first_chunk = std::min(readable, capacity_ - head_);
    std::memcpy(out, buffer_.data() + head_, first_chunk);
    const std::size_t second_chunk = readable - first_chunk;
    if (second_chunk > 0) {
        std::memcpy(out + first_chunk, buffer_.data(), second_chunk);
    }

    head_ = (head_ + readable) % capacity_;
    count_ -= readable;
    return readable;
}

void RingBuffer::clear() {
    std::lock_guard<std::mutex> lock(mutex_);
    head_ = 0;
    tail_ = 0;
    count_ = 0;
}

}  // namespace rtgcore
