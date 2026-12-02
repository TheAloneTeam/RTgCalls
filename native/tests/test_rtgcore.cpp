#include "rtgcore/audio_processor.hpp"
#include "rtgcore/c_api.h"
#include "rtgcore/ring_buffer.hpp"
#include "rtgcore/video_buffer.hpp"

#include <cassert>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <vector>

int main() {
    // RingBuffer tests
    rtgcore::RingBuffer rb(8);
    assert(rb.capacity() == 8);
    assert(rb.size() == 0);
    assert(rb.free_space() == 8);

    const std::vector<std::uint8_t> in1 = {1, 2, 3, 4, 5};
    assert(rb.write(in1.data(), in1.size()) == 5);
    assert(rb.size() == 5);

    std::vector<std::uint8_t> out(3);
    assert(rb.read(out.data(), out.size()) == 3);
    assert((out == std::vector<std::uint8_t>{1, 2, 3}));
    assert(rb.size() == 2);

    // Wrap-around write
    const std::vector<std::uint8_t> in2 = {6, 7, 8, 9, 10, 11};
    assert(rb.write(in2.data(), in2.size()) == 6);
    assert(rb.free_space() == 0);

    std::vector<std::uint8_t> all(8);
    assert(rb.read(all.data(), all.size()) == 8);
    assert((all == std::vector<std::uint8_t>{4, 5, 6, 7, 8, 9, 10, 11}));
    assert(rb.size() == 0);

    // Audio processor tests
    const std::int16_t pcm_in[4] = {1000, -1000, 30000, -30000};
    std::int16_t pcm_out[4] = {0, 0, 0, 0};
    rtgcore::scale_pcm16_volume(pcm_in, pcm_out, 4, 50);
    assert(pcm_out[0] == 500);
    assert(pcm_out[1] == -500);

    rtgcore::scale_pcm16_volume(pcm_in, pcm_out, 4, 200);
    assert(pcm_out[2] == 32767);
    assert(pcm_out[3] == -32768);

    const std::int16_t pcm_b[4] = {1000, 1000, 5000, -5000};
    rtgcore::mix_pcm16(pcm_in, pcm_b, pcm_out, 4);
    assert(pcm_out[0] == 2000);
    assert(pcm_out[1] == 0);
    assert(pcm_out[2] == 32767);
    assert(pcm_out[3] == -32768);

    const double rms = rtgcore::compute_rms_level(pcm_in, 4);
    assert(rms > 0.5 && rms < 1.0);

    // VideoFrameBuffer tests
    rtgcore::VideoFrameBuffer vbuf(2);
    assert(vbuf.push({1, 2}));
    assert(vbuf.push({3, 4}));
    assert(!vbuf.push({5, 6}));  // drops {1, 2}
    assert(vbuf.dropped_frames() == 1);
    auto f1 = vbuf.pop();
    assert(f1.has_value() && (*f1 == std::vector<std::uint8_t>{3, 4}));
    auto f2 = vbuf.pop();
    assert(f2.has_value() && (*f2 == std::vector<std::uint8_t>{5, 6}));
    assert(!vbuf.pop().has_value());

    // C ABI tests
    assert(rtgcore_version() != nullptr && std::strlen(rtgcore_version()) > 0);
    auto* c_rb = rtgcore_ring_buffer_create(16);
    assert(c_rb != nullptr);
    assert(rtgcore_ring_buffer_capacity(c_rb) == 16);
    const std::uint8_t c_data[4] = {9, 8, 7, 6};
    assert(rtgcore_ring_buffer_write(c_rb, c_data, 4) == 4);
    assert(rtgcore_ring_buffer_size(c_rb) == 4);
    std::uint8_t c_out[4] = {0};
    assert(rtgcore_ring_buffer_read(c_rb, c_out, 4) == 4);
    assert(c_out[0] == 9 && c_out[3] == 6);
    rtgcore_ring_buffer_destroy(c_rb);

    std::cout << "All RTgCore C++ unit tests passed.\n";
    return 0;
}
