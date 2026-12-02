#include "rtgcore/c_api.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    assert(rtgcore_init() == RTGCORE_OK);
    assert(rtgcore_abi_version() == RTGCORE_ABI_VERSION);
    assert(rtgcore_version() != NULL && strlen(rtgcore_version()) > 0);
    assert(strcmp(rtgcore_strerror(RTGCORE_OK), "ok") == 0);

    /* Ring buffer lifecycle */
    assert(rtgcore_ring_buffer_create(0) == NULL);
    rtgcore_ring_buffer_t* rb = rtgcore_ring_buffer_create(16);
    assert(rb != NULL);
    assert(rtgcore_ring_buffer_capacity(rb) == 16);

    const uint8_t msg[5] = {1, 2, 3, 4, 5};
    assert(rtgcore_ring_buffer_write(rb, msg, 5) == 5);
    assert(rtgcore_ring_buffer_size(rb) == 5);

    uint8_t out[5] = {0};
    assert(rtgcore_ring_buffer_read(rb, out, 5) == 5);
    assert(memcmp(msg, out, 5) == 0);
    rtgcore_ring_buffer_destroy(rb);

    /* Video buffer lifecycle */
    rtgcore_video_buffer_t* vb = rtgcore_video_buffer_create(2, 64);
    assert(vb != NULL);
    const uint8_t frame[4] = {10, 20, 30, 40};
    assert(rtgcore_video_buffer_push(vb, frame, 4) == RTGCORE_OK);
    assert(rtgcore_video_buffer_size(vb) == 1);

    uint8_t frame_out[8] = {0};
    size_t frame_len = 0;
    assert(rtgcore_video_buffer_pop(vb, frame_out, sizeof(frame_out), &frame_len) == RTGCORE_OK);
    assert(frame_len == 4);
    assert(memcmp(frame, frame_out, 4) == 0);
    assert(rtgcore_video_buffer_pop(vb, frame_out, sizeof(frame_out), &frame_len) == RTGCORE_ERR_NOT_FOUND);
    rtgcore_video_buffer_destroy(vb);

    /* Audio processing */
    const int16_t a[4] = {1000, -1000, 2000, -2000};
    const int16_t b[4] = {500, 500, 500, 500};
    int16_t scaled[4] = {0};
    int16_t mixed[4] = {0};
    rtgcore_scale_pcm16_volume(a, scaled, 4, 50);
    assert(scaled[0] == 500 && scaled[1] == -500);
    rtgcore_mix_pcm16(a, b, mixed, 4);
    assert(mixed[0] == 1500 && mixed[1] == -500);
    assert(rtgcore_compute_rms_level(a, 4) > 0.0);

    rtgcore_shutdown();
    printf("All RTgCore C API tests passed.\n");
    return 0;
}
