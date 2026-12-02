#pragma once

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#if defined(_WIN32)
#  define RTGCORE_API __declspec(dllexport)
#elif defined(__GNUC__) || defined(__clang__)
#  define RTGCORE_API __attribute__((visibility("default")))
#else
#  define RTGCORE_API
#endif

typedef struct rtgcore_ring_buffer rtgcore_ring_buffer_t;

RTGCORE_API const char* rtgcore_version(void);

RTGCORE_API rtgcore_ring_buffer_t* rtgcore_ring_buffer_create(size_t capacity);
RTGCORE_API void rtgcore_ring_buffer_destroy(rtgcore_ring_buffer_t* rb);
RTGCORE_API size_t rtgcore_ring_buffer_write(rtgcore_ring_buffer_t* rb, const uint8_t* data, size_t len);
RTGCORE_API size_t rtgcore_ring_buffer_read(rtgcore_ring_buffer_t* rb, uint8_t* out, size_t len);
RTGCORE_API size_t rtgcore_ring_buffer_size(const rtgcore_ring_buffer_t* rb);
RTGCORE_API size_t rtgcore_ring_buffer_capacity(const rtgcore_ring_buffer_t* rb);
RTGCORE_API void rtgcore_ring_buffer_clear(rtgcore_ring_buffer_t* rb);

RTGCORE_API void rtgcore_scale_pcm16_volume(
    const int16_t* input,
    int16_t* output,
    size_t sample_count,
    int volume_percent);

RTGCORE_API void rtgcore_mix_pcm16(
    const int16_t* a,
    const int16_t* b,
    int16_t* output,
    size_t sample_count);

RTGCORE_API double rtgcore_compute_rms_level(const int16_t* input, size_t sample_count);

#ifdef __cplusplus
}
#endif
