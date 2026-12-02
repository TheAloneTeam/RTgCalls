#pragma once

#include <cstddef>
#include <cstdint>
#include <mutex>
#include <vector>

namespace rtgcore {

/**
 * Thread-safe bounded byte ring buffer for real-time audio framing.
 */
class RingBuffer {
public:
    explicit RingBuffer(std::size_t capacity);

    std::size_t capacity() const noexcept { return capacity_; }
    std::size_t size() const;
    std::size_t free_space() const;

    /**
     * Write up to `len` bytes into the buffer. Returns actual bytes written.
     */
    std::size_t write(const std::uint8_t* data, std::size_t len);

    /**
     * Read up to `len` bytes from the buffer into `out`. Returns actual bytes read.
     */
    std::size_t read(std::uint8_t* out, std::size_t len);

    void clear();

private:
    const std::size_t capacity_;
    std::vector<std::uint8_t> buffer_;
    std::size_t head_ = 0;
    std::size_t tail_ = 0;
    std::size_t count_ = 0;
    mutable std::mutex mutex_;
};

}  // namespace rtgcore
