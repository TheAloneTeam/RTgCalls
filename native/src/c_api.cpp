#include "rtgcore/c_api.h"

#include <atomic>
#include <cstring>
#include <new>
#include <vector>

#include "rtgcore/audio_processor.hpp"
#include "rtgcore/ring_buffer.hpp"
#include "rtgcore/version.h"
#include "rtgcore/video_buffer.hpp"

struct rtgcore_ring_buffer {
    rtgcore::RingBuffer impl;
    explicit rtgcore_ring_buffer(size_t capacity) : impl(capacity) {}
};

struct rtgcore_video_buffer {
    rtgcore::VideoFrameBuffer impl;
    size_t max_frame_bytes;
    rtgcore_video_buffer(size_t max_frames, size_t max_bytes)
        : impl(max_frames), max_frame_bytes(max_bytes) {}
};

namespace {
std::atomic<bool> g_initialized{false};
}  // namespace

extern "C" {

const char* rtgcore_version(void) {
    return RTGCORE_VERSION;
}

uint32_t rtgcore_abi_version(void) {
    return RTGCORE_ABI_VERSION;
}

const char* rtgcore_strerror(int status) {
    switch (status) {
        case RTGCORE_OK:
            return "ok";
        case RTGCORE_ERR_INVALID_ARG:
            return "invalid argument";
        case RTGCORE_ERR_NULL_HANDLE:
            return "null handle";
        case RTGCORE_ERR_ALLOC:
            return "allocation failed";
        case RTGCORE_ERR_CAPACITY:
            return "buffer capacity exceeded";
        case RTGCORE_ERR_NOT_FOUND:
            return "item not found";
        default:
            return "unknown error";
    }
}

int rtgcore_init(void) {
    g_initialized.store(true, std::memory_order_release);
    return RTGCORE_OK;
}

void rtgcore_shutdown(void) {
    g_initialized.store(false, std::memory_order_release);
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
    if (rb == nullptr || (data == nullptr && len > 0)) {
        return 0;
    }
    return rb->impl.write(data, len);
}

size_t rtgcore_ring_buffer_read(rtgcore_ring_buffer_t* rb, uint8_t* out, size_t len) {
    if (rb == nullptr || (out == nullptr && len > 0)) {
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

rtgcore_video_buffer_t* rtgcore_video_buffer_create(size_t max_frames, size_t max_frame_bytes) {
    if (max_frames == 0 || max_frame_bytes == 0) {
        return nullptr;
    }
    return new (std::nothrow) rtgcore_video_buffer(max_frames, max_frame_bytes);
}

void rtgcore_video_buffer_destroy(rtgcore_video_buffer_t* vb) {
    delete vb;
}

int rtgcore_video_buffer_push(rtgcore_video_buffer_t* vb, const uint8_t* data, size_t len) {
    if (vb == nullptr) {
        return RTGCORE_ERR_NULL_HANDLE;
    }
    if (data == nullptr || len == 0 || len > vb->max_frame_bytes) {
        return RTGCORE_ERR_INVALID_ARG;
    }
    try {
        std::vector<uint8_t> frame(data, data + len);
        return vb->impl.push(std::move(frame)) ? RTGCORE_OK : RTGCORE_ERR_CAPACITY;
    } catch (...) {
        return RTGCORE_ERR_ALLOC;
    }
}

int rtgcore_video_buffer_pop(
    rtgcore_video_buffer_t* vb,
    uint8_t* out,
    size_t out_cap,
    size_t* out_len) {
    if (vb == nullptr) {
        return RTGCORE_ERR_NULL_HANDLE;
    }
    if (out == nullptr || out_len == nullptr) {
        return RTGCORE_ERR_INVALID_ARG;
    }
    try {
        auto frame = vb->impl.pop();
        if (!frame.has_value()) {
            *out_len = 0;
            return RTGCORE_ERR_NOT_FOUND;
        }
        if (frame->size() > out_cap) {
            *out_len = frame->size();
            return RTGCORE_ERR_CAPACITY;
        }
        std::memcpy(out, frame->data(), frame->size());
        *out_len = frame->size();
        return RTGCORE_OK;
    } catch (...) {
        return RTGCORE_ERR_ALLOC;
    }
}

size_t rtgcore_video_buffer_size(const rtgcore_video_buffer_t* vb) {
    return vb == nullptr ? 0 : vb->impl.size();
}

size_t rtgcore_video_buffer_capacity(const rtgcore_video_buffer_t* vb) {
    return vb == nullptr ? 0 : vb->impl.capacity();
}

void rtgcore_video_buffer_clear(rtgcore_video_buffer_t* vb) {
    if (vb != nullptr) {
        vb->impl.clear();
    }
}

void rtgcore_scale_pcm16_volume(
    const int16_t* input,
    int16_t* output,
    size_t sample_count,
    int volume_percent) {
    if (input == nullptr || output == nullptr || sample_count == 0) {
        return;
    }
    rtgcore::scale_pcm16_volume(input, output, sample_count, volume_percent);
}

void rtgcore_mix_pcm16(
    const int16_t* a,
    const int16_t* b,
    int16_t* output,
    size_t sample_count) {
    if (a == nullptr || b == nullptr || output == nullptr || sample_count == 0) {
        return;
    }
    rtgcore::mix_pcm16(a, b, output, sample_count);
}

double rtgcore_compute_rms_level(const int16_t* input, size_t sample_count) {
    if (input == nullptr || sample_count == 0) {
        return 0.0;
    }
    return rtgcore::compute_rms_level(input, sample_count);
}

}  // extern "C"
