#pragma once

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#if defined(_WIN32)
#  if defined(RTGCORE_STATIC)
#    define RTGCORE_API
#  elif defined(RTGCORE_EXPORTS)
#    define RTGCORE_API __declspec(dllexport)
#  else
#    define RTGCORE_API __declspec(dllimport)
#  endif
#elif defined(__GNUC__) || defined(__clang__)
#  define RTGCORE_API __attribute__((visibility("default")))
#else
#  define RTGCORE_API
#endif

#define RTGCORE_ABI_VERSION 1

typedef enum rtgcore_status {
    RTGCORE_OK = 0,
    RTGCORE_ERR_INVALID_ARG = -1,
    RTGCORE_ERR_NULL_HANDLE = -2,
    RTGCORE_ERR_ALLOC = -3,
    RTGCORE_ERR_CAPACITY = -4,
    RTGCORE_ERR_NOT_FOUND = -5
} rtgcore_status_t;

typedef struct rtgcore_ring_buffer rtgcore_ring_buffer_t;
typedef struct rtgcore_video_buffer rtgcore_video_buffer_t;

RTGCORE_API const char* rtgcore_version(void);
RTGCORE_API uint32_t rtgcore_abi_version(void);
RTGCORE_API const char* rtgcore_strerror(int status);
RTGCORE_API int rtgcore_init(void);
RTGCORE_API void rtgcore_shutdown(void);

RTGCORE_API rtgcore_ring_buffer_t* rtgcore_ring_buffer_create(size_t capacity);
RTGCORE_API void rtgcore_ring_buffer_destroy(rtgcore_ring_buffer_t* rb);
RTGCORE_API size_t rtgcore_ring_buffer_write(rtgcore_ring_buffer_t* rb, const uint8_t* data, size_t len);
RTGCORE_API size_t rtgcore_ring_buffer_read(rtgcore_ring_buffer_t* rb, uint8_t* out, size_t len);
RTGCORE_API size_t rtgcore_ring_buffer_size(const rtgcore_ring_buffer_t* rb);
RTGCORE_API size_t rtgcore_ring_buffer_capacity(const rtgcore_ring_buffer_t* rb);
RTGCORE_API void rtgcore_ring_buffer_clear(rtgcore_ring_buffer_t* rb);

RTGCORE_API rtgcore_video_buffer_t* rtgcore_video_buffer_create(size_t max_frames, size_t max_frame_bytes);
RTGCORE_API void rtgcore_video_buffer_destroy(rtgcore_video_buffer_t* vb);
RTGCORE_API int rtgcore_video_buffer_push(rtgcore_video_buffer_t* vb, const uint8_t* data, size_t len);
RTGCORE_API int rtgcore_video_buffer_pop(rtgcore_video_buffer_t* vb, uint8_t* out, size_t out_cap, size_t* out_len);
RTGCORE_API size_t rtgcore_video_buffer_size(const rtgcore_video_buffer_t* vb);
RTGCORE_API size_t rtgcore_video_buffer_capacity(const rtgcore_video_buffer_t* vb);
RTGCORE_API void rtgcore_video_buffer_clear(rtgcore_video_buffer_t* vb);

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
