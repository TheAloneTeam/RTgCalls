#include "rtgcore/c_api.h"

#include <new>

#include "rtgcore/audio_processor.hpp"
#include "rtgcore/ring_buffer.hpp"

struct rtgcore_ring_buffer {
    rtgcore::RingBuffer impl;
    explicit rtgcore_ring_buffer(size_t capacity) : impl(capacity) {}
};

extern "C" {

const char* rtgcore_version(void) {
    return "0.1.0";
}

rtgcore_ring_buffer_t* rtgcore_ring_buffer_create(size_t capacity) {
    if (capacity == 0) {
        return nullptr;
    }
    return new (std::nothrow) rtgcore_ring_buffer(capacity);
}

void rtgcore_ring_buffer_destroy(rtgcore_ring_buffer_t* rb) {
    delete rb;
}

size_t rtgcore_ring_buffer_write(rtgcore_ring_buffer_t* rb, const uint8_t* data, size_t len) {
    if (rb == nullptr) {
        return 0;
    }
    return rb->impl.write(data, len);
}

size_t rtgcore_ring_buffer_read(rtgcore_ring_buffer_t* rb, uint8_t* out, size_t len) {
    if (rb == nullptr) {
        return 0;
    }
    return rb->impl.read(out, len);
}

size_t rtgcore_ring_buffer_size(const rtgcore_ring_buffer_t* rb) {
    return rb == nullptr ? 0 : rb->impl.size();
}

size_t rtgcore_ring_buffer_capacity(const rtgcore_ring_buffer_t* rb) {
    return rb == nullptr ? 0 : rb->impl.capacity();
}

void rtgcore_ring_buffer_clear(rtgcore_ring_buffer_t* rb) {
    if (rb != nullptr) {
        rb->impl.clear();
    }
}

void rtgcore_scale_pcm16_volume(
    const int16_t* input,
    int16_t* output,
    size_t sample_count,
    int volume_percent) {
    rtgcore::scale_pcm16_volume(input, output, sample_count, volume_percent);
}

void rtgcore_mix_pcm16(
    const int16_t* a,
    const int16_t* b,
    int16_t* output,
    size_t sample_count) {
    rtgcore::mix_pcm16(a, b, output, sample_count);
}

double rtgcore_compute_rms_level(const int16_t* input, size_t sample_count) {
    return rtgcore::compute_rms_level(input, sample_count);
}

}  // extern "C"
